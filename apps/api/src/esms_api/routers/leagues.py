"""League, competition, schedule, standings, and demo bootstrap endpoints."""

from __future__ import annotations

import hashlib
import random
import secrets
from typing import Any

from esms_api.auth.security import get_optional_user, require_admin
from esms_api.config import get_settings
from esms_api.db.orm_models import (
    Competition,
    League,
    Lineup,
    Match,
    MatchEventRow,
    MatchPlayerStatRow,
    Player,
    Season,
    Standing,
    TacticSet,
    Team,
    TournamentTemplate,
    User,
)
from esms_api.db.session import get_db
from esms_api.routers.teams import (
    import_transfermarkt_clubs_into_league,
    remove_team_refs_from_rules,
    resolve_team_crests,
)
from esms_api.schemas import (
    BracketPreviewRequest,
    LeagueCreateRequest,
    LeagueFromTransfermarktRequest,
    LeagueParticipantsUpdateRequest,
    ManualRoundCreateRequest,
    SimulatorSettingsUpdateRequest,
    TournamentTemplatePayload,
    TournamentTemplatePublic,
)
from esms_api.services.demo_seed import generate_round_robin_pairs, seed_demo_league
from esms_api.services.match_application_service import (
    deserialize_tactics_matrix,
    rules_from_json,
    rules_to_settings_dict,
    serialize_tactics_matrix,
)
from esms_api.services.tournament_service import (
    build_default_knockout_rounds,
    build_league_playoff_bracket_template,
    build_prefixed_bracket_template,
    build_relegation_playoff_bracket_template,
    compute_group_standings,
    distribute_teams_into_groups,
    generate_balanced_round_robin_pairs,
    resolve_slot_team_id,
)
from esms_engine import Position, default_tactics_matrix_for_mode
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/leagues", tags=["leagues"])


def _knockout_stage_name(num_teams: int) -> str:
    if num_teams <= 2:
        return "Final"
    if num_teams <= 4:
        return "Semifinales"
    if num_teams <= 8:
        return "Cuartos de Final"
    if num_teams <= 16:
        return "Octavos de Final"
    return f"Ronda de {num_teams}"


async def _resolve_league_teams(
    db: AsyncSession, league: League, active_comp_id: str | None
) -> tuple[list[Team], dict[str, Team]]:
    """Resolve all teams participating in a League or Cup (domestic + cross-league participants)."""
    domestic_teams = (
        await db.execute(select(Team).where(Team.league_id == league.id).order_by(Team.abbr))
    ).scalars().all()
    team_map: dict[str, Team] = {t.id: t for t in domestic_teams}

    extra_ids: list[str] = []
    rules = league.rules_json if isinstance(league.rules_json, dict) else {}
    for pid in rules.get("participant_team_ids", []):
        if isinstance(pid, str) and pid not in team_map:
            extra_ids.append(pid)

    if active_comp_id:
        st_team_ids = (
            await db.execute(
                select(Standing.team_id).where(Standing.competition_id == active_comp_id)
            )
        ).scalars().all()
        for tid in st_team_ids:
            if tid not in team_map and tid not in extra_ids:
                extra_ids.append(tid)

        match_rows = (
            await db.execute(
                select(Match.home_team_id, Match.away_team_id).where(
                    Match.competition_id == active_comp_id
                )
            )
        ).all()
        for hid, aid in match_rows:
            if hid not in team_map and hid not in extra_ids:
                extra_ids.append(hid)
            if aid not in team_map and aid not in extra_ids:
                extra_ids.append(aid)

    if extra_ids:
        extra_teams = (
            await db.execute(select(Team).where(Team.id.in_(extra_ids)))
        ).scalars().all()
        for et in extra_teams:
            team_map[et.id] = et

    ordered_teams = sorted(team_map.values(), key=lambda t: (t.abbr, t.full_name))
    return ordered_teams, team_map


def _bracket_matches_groups(bracket_template: Any, group_names: set[str]) -> bool:
    """Return True when every GROUP_RANK slot in a bracket points to an existing group."""
    if not isinstance(bracket_template, list) or not bracket_template:
        return False
    referenced = {
        str(slot.get("group"))
        for stg in bracket_template
        if isinstance(stg, dict)
        for tie in (stg.get("ties") or [])
        if isinstance(tie, dict)
        for slot in (tie.get("home_slot"), tie.get("away_slot"))
        if isinstance(slot, dict) and slot.get("kind") == "GROUP_RANK" and slot.get("group")
    }
    return bool(referenced) and referenced.issubset(group_names)


def _split_knockout_ties_and_byes(
    team_ids: list[str],
    ko_rounds: list[dict[str, Any]],
    round_idx: int,
) -> tuple[list[tuple[str, str]], list[str]]:
    """Pair teams into knockout ties and compute fair BYEs matching the next round size."""
    n = len(team_ids)
    if n < 2:
        return [], list(team_ids)

    next_def = ko_rounds[round_idx + 1] if 0 <= round_idx + 1 < len(ko_rounds) else {}
    next_slots = int(next_def.get("slots_count") or 0) if isinstance(next_def, dict) else 0

    if next_slots >= 2 and 1 <= (n - next_slots) <= (n // 2):
        play_count = (n - next_slots) * 2
    else:
        play_count = n - (n % 2)

    usable = list(team_ids[:play_count])
    byes = list(team_ids[play_count:])
    pairs = [(usable[i], usable[i + 1]) for i in range(0, len(usable), 2)]
    return pairs, byes


def _summarize_draw_ties(
    tie_pairs: list[tuple[str, str]],
    byes: list[str],
    team_map: dict[str, Team],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build UI-friendly draw summary metadata for generated knockout ties and BYEs."""
    ties_summary = []
    for idx, (h_id, a_id) in enumerate(tie_pairs):
        ht = team_map.get(h_id)
        at = team_map.get(a_id)
        ties_summary.append(
            {
                "tie_index": idx,
                "home_team_id": h_id,
                "away_team_id": a_id,
                "home_abbr": ht.abbr if ht else h_id,
                "away_abbr": at.abbr if at else a_id,
                "home_name": ht.full_name if ht else h_id,
                "away_name": at.full_name if at else a_id,
            }
        )
    byes_summary = []
    for b_id in byes:
        bt = team_map.get(b_id)
        byes_summary.append(
            {
                "team_id": b_id,
                "abbr": bt.abbr if bt else b_id,
                "full_name": bt.full_name if bt else b_id,
            }
        )
    return ties_summary, byes_summary


def _prepare_tournament_rules(
    base_rules: dict[str, Any],
    *,
    team_ids: list[str],
    comp_format: str,
    group_size: int = 4,
    group_double_round: bool = False,
    knockout_double_leg: bool = False,
    tournament_config: dict[str, Any] | None = None,
    redraw_groups: bool = False,
) -> dict[str, Any]:
    """Normalize and populate group distribution, knockout rounds, and prefixed bracket into rules_json."""
    rules = dict(base_rules) if isinstance(base_rules, dict) else {}
    existing_tc = rules.get("tournament_config")
    tc: dict[str, Any] = (
        dict(tournament_config)
        if isinstance(tournament_config, dict)
        else (dict(existing_tc) if isinstance(existing_tc, dict) else {})
    )

    eff_group_size = int(tc.get("group_size") or group_size or 4)
    eff_group_double = bool(group_double_round)
    if tc.get("group_schedule_mode") == "DOUBLE_ROUND":
        eff_group_double = True
    elif tc.get("group_schedule_mode") in ("SINGLE_ROUND", "CUSTOM_ROUNDS"):
        eff_group_double = False

    eff_ko_double = bool(
        tc.get("knockout_double_leg")
        if "knockout_double_leg" in tc
        else (knockout_double_leg or comp_format == "KNOCKOUT_DOUBLE")
    )
    eff_final_single = bool(tc.get("final_single_leg", True))
    eff_direct = int(tc.get("direct_qualifiers_per_group", 2))
    eff_playoff = int(tc.get("playoff_qualifiers_per_group", 0))
    eff_po_double = bool(tc.get("playoff_double_leg", False))

    rules["format"] = comp_format
    rules["group_size"] = eff_group_size
    rules["group_double_round"] = eff_group_double
    rules["knockout_double_leg"] = eff_ko_double
    if tc.get("fixture_generation_mode"):
        rules["fixture_generation_mode"] = tc["fixture_generation_mode"]
    if tc.get("draw_mode") in ("FIXED_ORDER", "RANDOM_DRAW"):
        rules["draw_mode"] = tc["draw_mode"]

    if comp_format == "GROUPS_THEN_KNOCKOUT":
        tc.setdefault("initial_phase", "GROUPS")
        if team_ids:
            raw_custom_groups = tc.get("groups")
            keep_custom_groups = (
                isinstance(raw_custom_groups, dict)
                and bool(raw_custom_groups)
                and not redraw_groups
                and not rules.get("groups_auto")
                and not tc.get("groups_auto")
            )
            groups = distribute_teams_into_groups(
                team_ids,
                group_size=eff_group_size,
                custom_groups=raw_custom_groups if keep_custom_groups else None,
            )
            rules["groups"] = groups
            tc["groups"] = groups
            rules["groups_auto"] = not keep_custom_groups
            tc["groups_auto"] = not keep_custom_groups

            existing_bt = tc.get("bracket_template") or rules.get("bracket_template")
            bt_explicit_flag = tc.get("bracket_template_is_custom")
            is_bt_custom = (
                bool(existing_bt)
                and bt_explicit_flag is not False
                and (
                    bt_explicit_flag is True
                    or (not tc.get("bracket_template_auto") and not rules.get("bracket_template_auto"))
                )
            )
            if is_bt_custom and _bracket_matches_groups(existing_bt, set(groups.keys())):
                bracket_template = existing_bt
                rules["bracket_template_auto"] = False
                tc["bracket_template_auto"] = False
            else:
                bracket_template = build_prefixed_bracket_template(
                    group_names=list(groups.keys()),
                    direct_qualifiers_per_group=eff_direct,
                    playoff_qualifiers_per_group=eff_playoff,
                    playoff_double_leg=eff_po_double,
                    knockout_double_leg=eff_ko_double,
                    final_single_leg=eff_final_single,
                )
                rules["bracket_template_auto"] = True
                tc["bracket_template_auto"] = True
            rules["bracket_template"] = bracket_template
            tc["bracket_template"] = bracket_template
            if not rules.get("current_phase"):
                rules["current_phase"] = "Fase de Grupos"
        elif tc.get("target_team_count"):
            dummy_ids = [f"SLOT_{i + 1}" for i in range(int(tc["target_team_count"]))]
            dummy_groups = distribute_teams_into_groups(dummy_ids, group_size=eff_group_size)
            bt_explicit_flag = tc.get("bracket_template_is_custom")
            existing_bt = tc.get("bracket_template")
            if existing_bt and bt_explicit_flag is not False:
                bracket_template = existing_bt
                rules["bracket_template_auto"] = False
                tc["bracket_template_auto"] = False
            else:
                bracket_template = build_prefixed_bracket_template(
                    group_names=list(dummy_groups.keys()),
                    direct_qualifiers_per_group=eff_direct,
                    playoff_qualifiers_per_group=eff_playoff,
                    playoff_double_leg=eff_po_double,
                    knockout_double_leg=eff_ko_double,
                    final_single_leg=eff_final_single,
                )
                rules["bracket_template_auto"] = True
                tc["bracket_template_auto"] = True
            rules["bracket_template"] = bracket_template
            tc["bracket_template"] = bracket_template
    elif comp_format in ("KNOCKOUT_SINGLE", "KNOCKOUT_DOUBLE"):
        tc.setdefault("initial_phase", "KNOCKOUT")
        eff_count = len(team_ids) if len(team_ids) >= 2 else int(tc.get("target_team_count") or 0)
        ko_rounds = tc.get("knockout_rounds") or rules.get("knockout_rounds")
        ko_explicit_flag = tc.get("knockout_rounds_is_custom")
        if len(team_ids) >= 2:
            is_ko_custom = (
                bool(ko_rounds)
                and ko_explicit_flag is not False
                and (
                    ko_explicit_flag is True
                    or (not tc.get("knockout_rounds_auto") and not rules.get("knockout_rounds_auto"))
                )
            )
            if not is_ko_custom:
                ko_rounds = build_default_knockout_rounds(
                    eff_count, double_leg=eff_ko_double, final_single_leg=eff_final_single
                )
                rules["knockout_rounds_auto"] = True
                tc["knockout_rounds_auto"] = True
            else:
                rules["knockout_rounds_auto"] = False
                tc["knockout_rounds_auto"] = False
        else:
            if bool(ko_rounds) and ko_explicit_flag is not False:
                rules["knockout_rounds_auto"] = False
                tc["knockout_rounds_auto"] = False
            elif eff_count >= 2:
                ko_rounds = build_default_knockout_rounds(
                    eff_count, double_leg=eff_ko_double, final_single_leg=eff_final_single
                )
                rules["knockout_rounds_auto"] = True
                tc["knockout_rounds_auto"] = True
        if ko_rounds:
            rules["knockout_rounds"] = ko_rounds
            tc["knockout_rounds"] = ko_rounds
            if not rules.get("current_phase"):
                rules["current_phase"] = str(ko_rounds[0]["name"])
    else:
        tc.setdefault("initial_phase", "LEAGUE")
        eff_dir_prom = int(tc.get("direct_promotion_spots", 0))
        eff_po_bye = int(tc.get("promotion_playoff_bye_spots", 0))
        eff_po_r1 = int(tc.get("promotion_playoff_first_round_spots", 0))
        eff_rel_po = int(tc.get("relegation_playoff_spots", 0))
        eff_dir_rel = int(tc.get("direct_relegation_spots", 0))
        eff_rel_internal = bool(tc.get("relegation_playoff_internal", False))
        eff_rel_double = bool(tc.get("relegation_playoff_double_leg", True))
        eff_total = len(team_ids) if len(team_ids) >= 2 else int(tc.get("target_team_count") or 0)

        if eff_po_bye + eff_po_r1 >= 2:
            existing_bt = tc.get("bracket_template") or rules.get("bracket_template")
            bt_explicit_flag = tc.get("bracket_template_is_custom")
            is_bt_custom = bool(existing_bt) and bt_explicit_flag is True
            if is_bt_custom:
                league_bt = existing_bt
                rules["bracket_template_auto"] = False
                tc["bracket_template_auto"] = False
            else:
                league_bt = build_league_playoff_bracket_template(
                    direct_promotion_spots=eff_dir_prom,
                    bye_spots=eff_po_bye,
                    first_round_spots=eff_po_r1,
                    double_leg=eff_ko_double,
                    final_single_leg=eff_final_single,
                    max_rank=eff_total if eff_total >= 2 else None,
                )
                rules["bracket_template_auto"] = True
                tc["bracket_template_auto"] = True
            rules["bracket_template"] = league_bt
            tc["bracket_template"] = league_bt
        else:
            rules.pop("bracket_template", None)
            tc["bracket_template"] = []

        if eff_rel_internal and eff_rel_po >= 2 and eff_total >= 2:
            rel_bt = build_relegation_playoff_bracket_template(
                total_teams=eff_total,
                direct_relegation_spots=eff_dir_rel,
                relegation_playoff_spots=eff_rel_po,
                double_leg=eff_rel_double,
            )
            rules["relegation_bracket_template"] = rel_bt
            tc["relegation_bracket_template"] = rel_bt
        else:
            rules.pop("relegation_bracket_template", None)
            tc["relegation_bracket_template"] = []

        if (rules.get("bracket_template") or rules.get("relegation_bracket_template")) and not rules.get(
            "current_phase"
        ):
            rules["current_phase"] = "Liga Regular"

    if tc:
        rules["tournament_config"] = tc
    return rules


async def _generate_competition_fixtures(
    db: AsyncSession,
    league: League,
    comp: Competition,
    team_ids: list[str],
    comp_format: str,
    group_size: int = 4,
    group_double_round: bool = False,
    knockout_double_leg: bool = False,
    shuffle: bool | None = None,
    draw_seed: int | None = None,
    team_map: dict[str, Team] | None = None,
) -> int:
    """Create initial matches and standings for any competition format & tournament config."""
    pre_rules = dict(league.rules_json) if isinstance(league.rules_json, dict) else {}
    pre_tc = (
        pre_rules.get("tournament_config")
        if isinstance(pre_rules.get("tournament_config"), dict)
        else {}
    )
    should_shuffle = (
        shuffle
        if shuffle is not None
        else (
            pre_rules.get("draw_mode") == "RANDOM_DRAW"
            or pre_tc.get("draw_mode") == "RANDOM_DRAW"
        )
    )
    ordered_team_ids = list(team_ids)
    used_seed: int | None = None
    if should_shuffle and len(ordered_team_ids) >= 2:
        used_seed = draw_seed if draw_seed is not None else secrets.randbelow(1_000_000)
        random.Random(used_seed).shuffle(ordered_team_ids)

    t_map = dict(team_map) if team_map is not None else {}
    if not t_map and ordered_team_ids:
        db_teams = (
            await db.execute(select(Team).where(Team.id.in_(ordered_team_ids)))
        ).scalars().all()
        t_map = {t.id: t for t in db_teams}

    for tid in ordered_team_ids:
        st_exists = (
            await db.execute(
                select(Standing).where(
                    Standing.competition_id == comp.id, Standing.team_id == tid
                )
            )
        ).scalar_one_or_none()
        if st_exists is None:
            db.add(
                Standing(
                    competition_id=comp.id,
                    team_id=tid,
                    played=0,
                    won=0,
                    drawn=0,
                    lost=0,
                    gf=0,
                    ga=0,
                    gd=0,
                    points=0,
                    form_last_5="",
                )
            )

    rules = _prepare_tournament_rules(
        pre_rules,
        team_ids=ordered_team_ids,
        comp_format=comp_format,
        group_size=group_size,
        group_double_round=group_double_round,
        knockout_double_leg=knockout_double_leg,
        redraw_groups=should_shuffle,
    )
    tc = rules.get("tournament_config") if isinstance(rules.get("tournament_config"), dict) else {}
    comp.format = comp_format
    matches_created = 0

    if comp_format in ("LEAGUE_DOUBLE", "LEAGUE_SINGLE", "LEAGUE"):
        is_double = comp_format != "LEAGUE_SINGLE"
        comp.extra_time_enabled = False
        comp.penalties_enabled = False
        rules["current_phase"] = "REGULAR_SEASON"
        if tc.get("group_schedule_mode") == "CUSTOM_ROUNDS" and tc.get("custom_group_rounds"):
            fixtures = generate_balanced_round_robin_pairs(
                ordered_team_ids,
                schedule_mode="CUSTOM_ROUNDS",
                custom_rounds=int(tc["custom_group_rounds"]),
            )
        else:
            fixtures = generate_round_robin_pairs(ordered_team_ids, double_round=is_double)
        for rnd, h_id, a_id in fixtures:
            db.add(
                Match(
                    competition_id=comp.id,
                    round_number=rnd,
                    home_team_id=h_id,
                    away_team_id=a_id,
                    status="SCHEDULED",
                    stats_summary_json={"stage": "Liga Regular"},
                )
            )
            matches_created += 1
        rules["last_draw"] = {
            "stage": "Liga Regular",
            "seed": used_seed,
            "shuffled": should_shuffle,
            "ties": [],
            "byes": [],
            "groups": None,
        }

    elif comp_format in ("KNOCKOUT_SINGLE", "KNOCKOUT_DOUBLE"):
        ko_rounds = rules.get("knockout_rounds") if isinstance(rules.get("knockout_rounds"), list) else []
        first_round_def = ko_rounds[0] if ko_rounds else {}
        double_leg = (
            bool(first_round_def.get("double_leg"))
            if "double_leg" in first_round_def
            else (comp_format == "KNOCKOUT_DOUBLE")
        )
        comp.extra_time_enabled = not double_leg
        comp.penalties_enabled = not double_leg
        stage_name = str(
            first_round_def.get("name") or _knockout_stage_name(len(ordered_team_ids))
        )
        rules["current_phase"] = stage_name
        tie_pairs, byes = _split_knockout_ties_and_byes(ordered_team_ids, ko_rounds, 0)
        rules["current_byes"] = byes

        for t_idx, (h_id, a_id) in enumerate(tie_pairs):
            db.add(
                Match(
                    competition_id=comp.id,
                    round_number=1,
                    home_team_id=h_id,
                    away_team_id=a_id,
                    status="SCHEDULED",
                    stats_summary_json={
                        "stage": stage_name,
                        "leg": 1,
                        "total_legs": 2 if double_leg else 1,
                        "tie_index": t_idx,
                    },
                )
            )
            matches_created += 1
            if double_leg:
                db.add(
                    Match(
                        competition_id=comp.id,
                        round_number=2,
                        home_team_id=a_id,
                        away_team_id=h_id,
                        status="SCHEDULED",
                        stats_summary_json={
                            "stage": stage_name,
                            "leg": 2,
                            "total_legs": 2,
                            "tie_index": t_idx,
                        },
                    )
                )
                matches_created += 1
        ties_summary, byes_summary = _summarize_draw_ties(tie_pairs, byes, t_map)
        rules["last_draw"] = {
            "stage": stage_name,
            "seed": used_seed,
            "shuffled": should_shuffle,
            "ties": ties_summary,
            "byes": byes_summary,
            "groups": None,
        }

    elif comp_format == "GROUPS_THEN_KNOCKOUT":
        comp.extra_time_enabled = False
        comp.penalties_enabled = False
        groups: dict[str, list[str]] = rules.get("groups") or distribute_teams_into_groups(
            ordered_team_ids, group_size=group_size
        )
        rules["groups"] = groups
        rules["last_draw"] = {
            "stage": "Fase de Grupos",
            "seed": used_seed,
            "shuffled": should_shuffle,
            "ties": [],
            "byes": [],
            "groups": {
                g_name: [
                    {
                        "team_id": tid,
                        "abbr": t_map[tid].abbr if tid in t_map else tid,
                        "full_name": t_map[tid].full_name if tid in t_map else tid,
                    }
                    for tid in g_tids
                ]
                for g_name, g_tids in groups.items()
            },
        }
        rules["current_phase"] = "Fase de Grupos"

        sched_mode = str(tc.get("group_schedule_mode") or "")
        if sched_mode not in ("SINGLE_ROUND", "DOUBLE_ROUND", "CUSTOM_ROUNDS"):
            sched_mode = "DOUBLE_ROUND" if group_double_round else "SINGLE_ROUND"
        custom_rounds = (
            int(tc["custom_group_rounds"])
            if sched_mode == "CUSTOM_ROUNDS" and tc.get("custom_group_rounds")
            else None
        )

        for g_name, g_team_ids in groups.items():
            g_fixtures = generate_balanced_round_robin_pairs(
                g_team_ids,
                schedule_mode=sched_mode,
                custom_rounds=custom_rounds,
            )
            for rnd, h_id, a_id in g_fixtures:
                db.add(
                    Match(
                        competition_id=comp.id,
                        round_number=rnd,
                        home_team_id=h_id,
                        away_team_id=a_id,
                        status="SCHEDULED",
                        stats_summary_json={"stage": "Fase de Grupos", "group": g_name},
                    )
                )
                matches_created += 1

    league.rules_json = rules
    return matches_created


@router.get("")
async def list_leagues(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    leagues = (await db.execute(select(League).order_by(League.created_at.desc()))).scalars().all()
    count_rows = (
        await db.execute(
            select(Season.league_id, func.count(Match.id))
            .join(Competition, Competition.season_id == Season.id)
            .join(Match, Match.competition_id == Competition.id)
            .group_by(Season.league_id)
        )
    ).all()
    counts_by_league = {str(lid): int(cnt) for lid, cnt in count_rows}
    return [
        {
            "id": lg.id,
            "name": lg.name,
            "slug": lg.slug,
            "rules_json": lg.rules_json,
            "created_at": lg.created_at,
            "matches_count": counts_by_league.get(lg.id, 0),
        }
        for lg in leagues
    ]


def _apply_engine_mode_rules(
    rules: dict[str, Any],
    *,
    engine_mode: str,
    max_bench: int | None = None,
    max_subs_regular: int | None = None,
    max_sub_windows_regular: int | None = None,
) -> dict[str, Any]:
    """Configure MODERN or LEGACY (6-pos / 27-col + FIFA subs & bench) policy in rules_json."""
    normalized_mode = "LEGACY" if str(engine_mode).upper() == "LEGACY" else "MODERN"
    out = dict(rules)
    out["engine_mode"] = normalized_mode

    if normalized_mode == "LEGACY":
        eff_bench = max_bench if max_bench is not None else int(out.get("max_bench") or 12)
        eff_subs = (
            max_subs_regular
            if max_subs_regular is not None
            else int(out.get("max_subs_regular") or 5)
        )
        eff_windows = (
            max_sub_windows_regular
            if max_sub_windows_regular is not None
            else int(out.get("max_sub_windows_regular") or 3)
        )
        out["max_bench"] = eff_bench
        out["max_subs_regular"] = eff_subs
        out["max_sub_windows_regular"] = eff_windows
        out.setdefault("extra_time_extra_sub", 1)
        out.setdefault("extra_time_extra_window", 1)
        existing_fp = dict(out.get("formation_policy") or {})
        existing_fp["allowed_positions"] = ["GK", "DF", "DM", "MF", "AM", "FW"]
        existing_fp.setdefault(
            "max_per_position",
            {"GK": 1, "DF": 5, "DM": 3, "MF": 5, "AM": 3, "FW": 3},
        )
        existing_fp.setdefault("min_defenders", 3)
        existing_fp.setdefault("max_defenders", 5)
        existing_fp.setdefault("min_midfielders", 2)
        existing_fp.setdefault("max_midfielders", 6)
        existing_fp.setdefault("min_forwards", 1)
        existing_fp.setdefault("max_forwards", 3)
        eff_bench = max(5, min(12, eff_bench))
        out["max_bench"] = eff_bench
        existing_fp["min_bench"] = max(5, min(eff_bench, int(existing_fp.get("min_bench", 5) or 5)))
        existing_fp["max_bench"] = eff_bench
        out["formation_policy"] = existing_fp
    else:
        existing_fp = (
            dict(out["formation_policy"]) if isinstance(out.get("formation_policy"), dict) else {}
        )
        existing_fp.pop("allowed_positions", None)
        eff_bench = max(
            5,
            min(
                12,
                max_bench if max_bench is not None else int(out.get("max_bench") or existing_fp.get("max_bench") or 12),
            ),
        )
        out["max_bench"] = eff_bench
        existing_fp["min_bench"] = max(5, min(eff_bench, int(existing_fp.get("min_bench", 5) or 5)))
        existing_fp["max_bench"] = eff_bench
        out["formation_policy"] = existing_fp
        if max_subs_regular is not None:
            out["max_subs_regular"] = max_subs_regular
        if max_sub_windows_regular is not None:
            out["max_sub_windows_regular"] = max_sub_windows_regular
    return out


async def _initialize_league_hierarchy(
    db: AsyncSession,
    *,
    name: str,
    slug: str,
    competition_type: str,
    comp_format: str,
    group_size: int,
    group_double_round: bool,
    knockout_double_leg: bool,
    existing_participant_ids: list[str],
    base_rules: dict[str, Any],
    tournament_config: dict[str, Any] | None = None,
    engine_mode: str = "MODERN",
    max_bench: int | None = None,
    max_subs_regular: int | None = None,
    max_sub_windows_regular: int | None = None,
) -> tuple[League, Season, Competition, list[str], set[str]]:
    """Validate unique slug, initialize League/Season/Competition, and link existing teams."""
    existing = (await db.execute(select(League).where(League.slug == slug))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Ya existe una competición con ese slug.")

    unique_participants = list(dict.fromkeys(existing_participant_ids))
    rules_json: dict[str, Any] = _apply_engine_mode_rules(
        {
            **base_rules,
            "competition_type": competition_type,
            "format": comp_format,
            "participant_team_ids": unique_participants,
            "group_size": group_size,
            "group_double_round": group_double_round,
            "knockout_double_leg": knockout_double_leg,
        },
        engine_mode=engine_mode,
        max_bench=max_bench,
        max_subs_regular=max_subs_regular,
        max_sub_windows_regular=max_sub_windows_regular,
    )
    if tournament_config is not None:
        rules_json["tournament_config"] = tournament_config

    league = League(name=name, slug=slug, rules_json=rules_json)
    db.add(league)
    await db.flush()
    season = Season(league_id=league.id, name="Temporada 1", status="ACTIVE")
    db.add(season)
    await db.flush()
    comp = Competition(
        season_id=season.id,
        name=name,
        format=comp_format,
        extra_time_enabled=(comp_format == "KNOCKOUT_SINGLE"),
        penalties_enabled=(comp_format == "KNOCKOUT_SINGLE"),
    )
    db.add(comp)
    await db.flush()

    valid_team_ids: list[str] = []
    existing_abbrs: set[str] = set()
    if unique_participants:
        found_teams = (
            await db.execute(select(Team).where(Team.id.in_(unique_participants)))
        ).scalars().all()
        found_map = {t.id: t for t in found_teams}
        valid_team_ids = [tid for tid in unique_participants if tid in found_map]
        existing_abbrs = {found_map[tid].abbr.upper() for tid in valid_team_ids}
        for tid in valid_team_ids:
            db.add(
                Standing(
                    competition_id=comp.id,
                    team_id=tid,
                    played=0,
                    won=0,
                    drawn=0,
                    lost=0,
                    gf=0,
                    ga=0,
                    gd=0,
                    points=0,
                    form_last_5="",
                )
            )
    league.rules_json = _prepare_tournament_rules(
        rules_json,
        team_ids=valid_team_ids,
        comp_format=comp_format,
        group_size=group_size,
        group_double_round=group_double_round,
        knockout_double_leg=knockout_double_leg,
        tournament_config=tournament_config,
    )
    return league, season, comp, valid_team_ids, existing_abbrs


@router.post("/bracket-preview")
async def preview_tournament_bracket(
    payload: BracketPreviewRequest,
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    """Preview group partitioning, rounds count, knockout roadmap, and prefixed bracket without saving."""
    dummy_ids = [f"EQ-{i + 1}" for i in range(payload.team_count)]
    if payload.initial_phase == "KNOCKOUT":
        ko_rounds = build_default_knockout_rounds(
            payload.team_count,
            double_leg=payload.knockout_double_leg,
            final_single_leg=payload.final_single_leg,
        )
        return {
            "groups_count": 0,
            "groups_summary": [],
            "group_rounds_count": 0,
            "knockout_rounds": ko_rounds,
            "bracket_template": [],
        }

    groups = distribute_teams_into_groups(dummy_ids, group_size=payload.group_size)
    first_group_len = len(next(iter(groups.values()))) if groups else payload.team_count
    cycle = first_group_len - 1 if first_group_len % 2 == 0 else first_group_len
    if payload.group_schedule_mode == "DOUBLE_ROUND":
        group_rounds_count = cycle * 2
    elif payload.group_schedule_mode == "CUSTOM_ROUNDS":
        group_rounds_count = max(1, int(payload.custom_group_rounds or cycle))
    else:
        group_rounds_count = cycle

    bracket_template = build_prefixed_bracket_template(
        group_names=list(groups.keys()),
        direct_qualifiers_per_group=payload.direct_qualifiers_per_group,
        playoff_qualifiers_per_group=payload.playoff_qualifiers_per_group,
        playoff_double_leg=payload.playoff_double_leg,
        knockout_double_leg=payload.knockout_double_leg,
        final_single_leg=payload.final_single_leg,
    )
    ko_rounds = [
        {
            "name": stg["stage_name"],
            "double_leg": bool(stg["double_leg"]),
            "slots_count": len(stg["ties"]) * 2,
        }
        for stg in bracket_template
    ]
    return {
        "groups_count": len(groups),
        "groups_summary": [
            {"group_name": g_name, "team_count": len(g_tids)} for g_name, g_tids in groups.items()
        ],
        "group_rounds_count": group_rounds_count,
        "knockout_rounds": ko_rounds,
        "bracket_template": bracket_template,
    }


def _serialize_tournament_template(row: TournamentTemplate) -> dict[str, Any]:
    cfg = dict(row.config_json) if isinstance(row.config_json, dict) else {}
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "competition_type": cfg.get("competition_type") or "CUP",
        "format": cfg.get("format") or "KNOCKOUT_SINGLE",
        "engine_mode": cfg.get("engine_mode") or "MODERN",
        "max_bench": cfg.get("max_bench"),
        "auto_generate_schedule": bool(cfg.get("auto_generate_schedule", True)),
        "tournament_config": dict(cfg.get("tournament_config") or {}),
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _build_template_config_json(payload: TournamentTemplatePayload) -> dict[str, Any]:
    return {
        "competition_type": payload.competition_type,
        "format": payload.format,
        "engine_mode": payload.engine_mode,
        "max_bench": payload.max_bench,
        "auto_generate_schedule": bool(payload.auto_generate_schedule),
        "tournament_config": payload.tournament_config.model_dump(),
    }


@router.get("/templates", response_model=list[TournamentTemplatePublic])
async def list_tournament_templates(
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """Return all reusable tournament format templates sorted by name."""
    rows = (
        await db.execute(select(TournamentTemplate).order_by(TournamentTemplate.name))
    ).scalars().all()
    return [_serialize_tournament_template(r) for r in rows]


@router.post(
    "/templates",
    response_model=TournamentTemplatePublic,
    status_code=status.HTTP_201_CREATED,
)
async def create_tournament_template(
    payload: TournamentTemplatePayload,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Save a reusable competition format template (without participants)."""
    existing = (await db.execute(select(TournamentTemplate))).scalars().all()
    target_cf = payload.name.casefold()
    if any(r.name.casefold() == target_cf for r in existing):
        raise HTTPException(
            status_code=409,
            detail=f"Ya existe una plantilla llamada '{payload.name}'.",
        )
    row = TournamentTemplate(
        name=payload.name,
        description=payload.description,
        config_json=_build_template_config_json(payload),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _serialize_tournament_template(row)


@router.put("/templates/{template_id}", response_model=TournamentTemplatePublic)
async def update_tournament_template(
    template_id: str,
    payload: TournamentTemplatePayload,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Update an existing tournament template so new competitions inherit the revised format."""
    row = (
        await db.execute(
            select(TournamentTemplate).where(TournamentTemplate.id == template_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Plantilla de torneo no encontrada.")

    others = (
        await db.execute(
            select(TournamentTemplate).where(TournamentTemplate.id != template_id)
        )
    ).scalars().all()
    target_cf = payload.name.casefold()
    if any(r.name.casefold() == target_cf for r in others):
        raise HTTPException(
            status_code=409,
            detail=f"Ya existe otra plantilla llamada '{payload.name}'.",
        )

    row.name = payload.name
    row.description = payload.description
    row.config_json = _build_template_config_json(payload)
    await db.commit()
    await db.refresh(row)
    return _serialize_tournament_template(row)


@router.delete("/templates/{template_id}")
async def delete_tournament_template(
    template_id: str,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delete a saved tournament format template."""
    row = (
        await db.execute(
            select(TournamentTemplate).where(TournamentTemplate.id == template_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Plantilla de torneo no encontrada.")
    await db.delete(row)
    await db.commit()
    return {"deleted": True, "id": template_id}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_league(
    payload: LeagueCreateRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tc_dict = payload.tournament_config.model_dump() if payload.tournament_config else None
    league, season, comp, valid_team_ids, _ = await _initialize_league_hierarchy(
        db,
        name=payload.name,
        slug=payload.slug,
        competition_type=payload.competition_type,
        comp_format=payload.format,
        group_size=payload.group_size,
        group_double_round=payload.group_double_round,
        knockout_double_leg=payload.knockout_double_leg,
        existing_participant_ids=payload.participant_team_ids,
        base_rules=payload.rules_json,
        tournament_config=tc_dict,
        engine_mode=payload.engine_mode,
        max_bench=payload.max_bench,
        max_subs_regular=payload.max_subs_regular,
        max_sub_windows_regular=payload.max_sub_windows_regular,
    )

    is_manual = bool(tc_dict and tc_dict.get("fixture_generation_mode") == "MANUAL_BY_ROUND")
    matches_created = 0
    if payload.auto_generate_schedule and not is_manual and len(valid_team_ids) >= 2:
        matches_created = await _generate_competition_fixtures(
            db,
            league=league,
            comp=comp,
            team_ids=valid_team_ids,
            comp_format=payload.format,
            group_size=payload.group_size,
            group_double_round=payload.group_double_round,
            knockout_double_leg=payload.knockout_double_leg,
        )

    await db.commit()
    return {
        "id": league.id,
        "slug": league.slug,
        "season_id": season.id,
        "competition_id": comp.id,
        "competition_type": payload.competition_type,
        "format": payload.format,
        "engine_mode": payload.engine_mode,
        "participants_count": len(valid_team_ids),
        "matches_created": matches_created,
    }


@router.post("/from-transfermarkt", status_code=status.HTTP_201_CREATED)
async def create_league_from_transfermarkt(
    payload: LeagueFromTransfermarktRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Create a competition/division and concurrently import only the selected Transfermarkt clubs."""
    tc_dict = payload.tournament_config.model_dump() if payload.tournament_config else None
    league, season, comp, valid_existing_ids, existing_abbrs = await _initialize_league_hierarchy(
        db,
        name=payload.name.strip(),
        slug=payload.slug.strip(),
        competition_type=payload.competition_type,
        comp_format=payload.format,
        group_size=payload.group_size,
        group_double_round=payload.group_double_round,
        knockout_double_leg=payload.knockout_double_leg,
        existing_participant_ids=payload.existing_participant_team_ids,
        base_rules=payload.rules_json,
        tournament_config=tc_dict,
        engine_mode=payload.engine_mode,
        max_bench=payload.max_bench,
        max_subs_regular=payload.max_subs_regular,
        max_sub_windows_regular=payload.max_sub_windows_regular,
    )

    created_teams, failed_clubs = await import_transfermarkt_clubs_into_league(
        db,
        league=league,
        clubs=payload.clubs,
        existing_abbrs=existing_abbrs,
        attach_to_standings=True,
    )

    all_team_ids = list(
        dict.fromkeys([*valid_existing_ids, *(t["team_id"] for t in created_teams)])
    )
    rules = dict(league.rules_json) if isinstance(league.rules_json, dict) else {}
    rules["participant_team_ids"] = all_team_ids
    league.rules_json = _prepare_tournament_rules(
        rules,
        team_ids=all_team_ids,
        comp_format=payload.format,
        group_size=payload.group_size,
        group_double_round=payload.group_double_round,
        knockout_double_leg=payload.knockout_double_leg,
        tournament_config=tc_dict,
    )

    is_manual = bool(tc_dict and tc_dict.get("fixture_generation_mode") == "MANUAL_BY_ROUND")
    matches_created = 0
    if payload.auto_generate_schedule and not is_manual and len(all_team_ids) >= 2:
        matches_created = await _generate_competition_fixtures(
            db,
            league=league,
            comp=comp,
            team_ids=all_team_ids,
            comp_format=payload.format,
            group_size=payload.group_size,
            group_double_round=payload.group_double_round,
            knockout_double_leg=payload.knockout_double_leg,
        )

    await db.commit()
    return {
        "id": league.id,
        "slug": league.slug,
        "season_id": season.id,
        "competition_id": comp.id,
        "competition_type": payload.competition_type,
        "format": payload.format,
        "engine_mode": payload.engine_mode,
        "participants_count": len(all_team_ids),
        "teams_created": len(created_teams),
        "teams": created_teams,
        "failed_clubs": failed_clubs,
        "matches_created": matches_created,
    }


@router.put("/{league_id}/participants")
async def update_league_participants(
    league_id: str,
    payload: LeagueParticipantsUpdateRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Update participating teams and/or format settings for a Competition/Cup."""
    league = (await db.execute(select(League).where(League.id == league_id))).scalar_one_or_none()
    if league is None:
        raise HTTPException(status_code=404, detail="Competición no encontrada.")

    seasons = (
        await db.execute(select(Season).where(Season.league_id == league.id))
    ).scalars().all()
    season_ids = [s.id for s in seasons]
    comps = (
        (
            await db.execute(
                select(Competition).where(Competition.season_id.in_(season_ids))
            )
        )
        .scalars()
        .all()
        if season_ids
        else []
    )

    unique_ids = list(dict.fromkeys(payload.participant_team_ids))
    valid_teams = (
        (await db.execute(select(Team).where(Team.id.in_(unique_ids)))).scalars().all()
        if unique_ids
        else []
    )
    valid_map = {t.id: t for t in valid_teams}
    valid_ids = [tid for tid in unique_ids if tid in valid_map]

    rules = dict(league.rules_json) if isinstance(league.rules_json, dict) else {}
    rules["participant_team_ids"] = valid_ids
    if payload.format is not None:
        rules["format"] = payload.format
    if payload.group_size is not None:
        rules["group_size"] = payload.group_size
    if payload.group_double_round is not None:
        rules["group_double_round"] = payload.group_double_round
    if payload.knockout_double_leg is not None:
        rules["knockout_double_leg"] = payload.knockout_double_leg
    if (
        payload.engine_mode is not None
        or payload.max_bench is not None
        or payload.max_subs_regular is not None
        or payload.max_sub_windows_regular is not None
    ):
        rules = _apply_engine_mode_rules(
            rules,
            engine_mode=payload.engine_mode or str(rules.get("engine_mode") or "MODERN"),
            max_bench=payload.max_bench,
            max_subs_regular=payload.max_subs_regular,
            max_sub_windows_regular=payload.max_sub_windows_regular,
        )
    tc_override = payload.tournament_config.model_dump() if payload.tournament_config else None
    league.rules_json = _prepare_tournament_rules(
        rules,
        team_ids=valid_ids,
        comp_format=str(rules.get("format") or "LEAGUE_DOUBLE"),
        group_size=int(rules.get("group_size", 4)),
        group_double_round=bool(rules.get("group_double_round", False)),
        knockout_double_leg=bool(rules.get("knockout_double_leg", False)),
        tournament_config=tc_override,
    )

    for comp in comps:
        if payload.format is not None:
            comp.format = payload.format
            comp.extra_time_enabled = payload.format == "KNOCKOUT_SINGLE"
            comp.penalties_enabled = payload.format == "KNOCKOUT_SINGLE"

        existing_standings = (
            await db.execute(select(Standing).where(Standing.competition_id == comp.id))
        ).scalars().all()
        existing_map = {st.team_id: st for st in existing_standings}

        for tid in valid_ids:
            if tid not in existing_map:
                db.add(
                    Standing(
                        competition_id=comp.id,
                        team_id=tid,
                        played=0,
                        won=0,
                        drawn=0,
                        lost=0,
                        gf=0,
                        ga=0,
                        gd=0,
                        points=0,
                        form_last_5="",
                    )
                )

        domestic_ids = set(
            (
                await db.execute(select(Team.id).where(Team.league_id == league.id))
            ).scalars().all()
        )
        keep_ids = set(valid_ids) | domestic_ids
        for tid, st in existing_map.items():
            if tid not in keep_ids and st.played == 0:
                await db.delete(st)

    await db.commit()
    return {
        "league_id": league.id,
        "participant_team_ids": valid_ids,
        "format": rules.get("format", "LEAGUE_DOUBLE"),
    }


@router.delete("/{league_id}")
async def delete_league(
    league_id: str,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delete a League or Cup and all its matches, standings, seasons, and domestic teams."""
    league = (await db.execute(select(League).where(League.id == league_id))).scalar_one_or_none()
    if league is None:
        raise HTTPException(status_code=404, detail="Competición no encontrada.")

    seasons = (
        await db.execute(select(Season).where(Season.league_id == league_id))
    ).scalars().all()
    season_ids = [s.id for s in seasons]
    comp_ids: list[str] = []
    if season_ids:
        comps = (
            await db.execute(select(Competition).where(Competition.season_id.in_(season_ids)))
        ).scalars().all()
        comp_ids = [c.id for c in comps]

    domestic_teams = (
        await db.execute(select(Team).where(Team.league_id == league_id))
    ).scalars().all()
    domestic_team_ids = [t.id for t in domestic_teams]

    # Collect all matches belonging to this league's competitions OR involving its domestic teams
    match_conditions = []
    if comp_ids:
        match_conditions.append(Match.competition_id.in_(comp_ids))
    if domestic_team_ids:
        match_conditions.append(Match.home_team_id.in_(domestic_team_ids))
        match_conditions.append(Match.away_team_id.in_(domestic_team_ids))

    if match_conditions:
        matches = (
            await db.execute(select(Match).where(or_(*match_conditions)))
        ).scalars().all()
        if any(m.status in ("QUEUED", "SIMULATING") for m in matches):
            raise HTTPException(
                status_code=409,
                detail="No se puede eliminar la competición mientras tiene partidos en cola o simulándose.",
            )
        match_ids = [m.id for m in matches]
        if match_ids:
            await db.execute(
                delete(MatchEventRow).where(MatchEventRow.match_id.in_(match_ids))
            )
            await db.execute(
                delete(MatchPlayerStatRow).where(MatchPlayerStatRow.match_id.in_(match_ids))
            )
            await db.execute(
                delete(Lineup).where(Lineup.match_id.in_(match_ids))
            )
            await db.execute(delete(Match).where(Match.id.in_(match_ids)))

    if comp_ids:
        await db.execute(delete(Standing).where(Standing.competition_id.in_(comp_ids)))
        await db.execute(delete(Competition).where(Competition.id.in_(comp_ids)))

    if season_ids:
        await db.execute(delete(Season).where(Season.id.in_(season_ids)))

    if domestic_team_ids:
        await db.execute(delete(Standing).where(Standing.team_id.in_(domestic_team_ids)))
        await db.execute(
            delete(Lineup).where(Lineup.team_id.in_(domestic_team_ids))
        )
        await db.execute(
            delete(MatchPlayerStatRow).where(
                MatchPlayerStatRow.team_id.in_(domestic_team_ids)
            )
        )
        await db.execute(delete(Player).where(Player.team_id.in_(domestic_team_ids)))
        await db.execute(delete(Team).where(Team.id.in_(domestic_team_ids)))
        removed_set = set(domestic_team_ids)
        other_leagues = (
            await db.execute(select(League).where(League.id != league_id))
        ).scalars().all()
        for other_lg in other_leagues:
            cleaned_rules, changed = remove_team_refs_from_rules(other_lg.rules_json, removed_set)
            if changed and cleaned_rules is not None:
                other_lg.rules_json = cleaned_rules

    deleted_name = league.name
    deleted_slug = league.slug
    await db.delete(league)
    await db.commit()
    return {
        "deleted_league_id": league_id,
        "name": deleted_name,
        "slug": deleted_slug,
        "domestic_teams_deleted": len(domestic_team_ids),
    }


@router.delete("/{league_id}/schedule")
async def delete_league_schedule(
    league_id: str,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delete all generated matches and reset standings/progress to return to 'sin generar'."""
    league = (await db.execute(select(League).where(League.id == league_id))).scalar_one_or_none()
    if league is None:
        raise HTTPException(status_code=404, detail="Competición no encontrada.")

    season_ids = (
        await db.execute(select(Season.id).where(Season.league_id == league_id))
    ).scalars().all()
    comp_ids: list[str] = []
    if season_ids:
        comp_ids = (
            await db.execute(select(Competition.id).where(Competition.season_id.in_(season_ids)))
        ).scalars().all()

    matches_deleted = 0
    if comp_ids:
        match_ids = (
            await db.execute(select(Match.id).where(Match.competition_id.in_(comp_ids)))
        ).scalars().all()
        if match_ids:
            await db.execute(delete(MatchEventRow).where(MatchEventRow.match_id.in_(match_ids)))
            await db.execute(
                delete(MatchPlayerStatRow).where(MatchPlayerStatRow.match_id.in_(match_ids))
            )
            await db.execute(delete(Lineup).where(Lineup.match_id.in_(match_ids)))
            await db.execute(delete(Match).where(Match.id.in_(match_ids)))
            matches_deleted = len(match_ids)

        await db.execute(
            update(Standing)
            .where(Standing.competition_id.in_(comp_ids))
            .values(
                played=0,
                won=0,
                drawn=0,
                lost=0,
                gf=0,
                ga=0,
                gd=0,
                points=0,
                form_last_5="",
            )
        )

    rules = dict(league.rules_json) if isinstance(league.rules_json, dict) else {}
    for transient_key in (
        "current_phase",
        "champion_team_id",
        "playoff_winner_team_id",
        "permanence_winner_team_ids",
        "permanence_loser_team_ids",
        "postseason_step_idx",
        "resolved_tie_winners",
        "current_byes",
        "last_completed_round",
        "last_draw",
    ):
        rules.pop(transient_key, None)
    league.rules_json = rules

    await db.commit()
    return {
        "league_id": league_id,
        "name": league.name,
        "matches_deleted": matches_deleted,
    }


@router.post("/demo-seed")
async def bootstrap_demo(
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    settings = get_settings()
    if settings.app_env.strip().lower() not in (
        "development",
        "dev",
        "test",
        "testing",
    ) and (user is None or user.role != "ADMIN"):
        raise HTTPException(
            status_code=403,
            detail="Solo ADMIN puede sembrar ligas demo fuera de desarrollo.",
        )
    return await seed_demo_league(db)


@router.get("/{league_id}/overview")
async def get_league_overview(
    league_id: str, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    league = (await db.execute(select(League).where(League.id == league_id))).scalar_one_or_none()
    if league is None:
        raise HTTPException(status_code=404, detail="Liga no encontrada.")

    seasons = (
        await db.execute(select(Season).where(Season.league_id == league.id))
    ).scalars().all()
    season_ids = [s.id for s in seasons]
    competitions = (
        (
            await db.execute(
                select(Competition).where(Competition.season_id.in_(season_ids))
            )
        )
        .scalars()
        .all()
        if season_ids
        else []
    )
    active_comp = competitions[0] if competitions else None
    active_comp_id = active_comp.id if active_comp else None

    teams, team_map = await _resolve_league_teams(db, league, active_comp_id)
    crest_map = await resolve_team_crests(db, list(team_map.keys()))

    rules = league.rules_json if isinstance(league.rules_json, dict) else {}
    comp_format = str(
        rules.get("format") or (active_comp.format if active_comp else "") or "LEAGUE_DOUBLE"
    )
    is_direct_knockout = comp_format in ("KNOCKOUT_SINGLE", "KNOCKOUT_DOUBLE")

    standings_rows: list[dict[str, Any]] = []
    matches_rows: list[dict[str, Any]] = []
    raw_matches: list[Match] = []

    if active_comp_id:
        if not is_direct_knockout:
            raw_standings = (
                await db.execute(
                    select(Standing)
                    .where(Standing.competition_id == active_comp_id)
                    .order_by(Standing.points.desc(), Standing.gd.desc(), Standing.gf.desc())
                )
            ).scalars().all()
            for idx, st in enumerate(raw_standings, start=1):
                t = team_map.get(st.team_id)
                standings_rows.append(
                    {
                        "rank": idx,
                        "team_id": st.team_id,
                        "abbr": t.abbr if t else "???",
                        "full_name": t.full_name if t else "Desconocido",
                        "crest_url": crest_map.get(st.team_id),
                        "played": st.played,
                        "won": st.won,
                        "drawn": st.drawn,
                        "lost": st.lost,
                        "gf": st.gf,
                        "ga": st.ga,
                        "gd": st.gd,
                        "points": st.points,
                        "form_last_5": st.form_last_5,
                    }
                )

        raw_matches = (
            await db.execute(
                select(Match)
                .where(Match.competition_id == active_comp_id)
                .order_by(Match.round_number, Match.id)
            )
        ).scalars().all()
        for m in raw_matches:
            ht = team_map.get(m.home_team_id)
            at = team_map.get(m.away_team_id)
            matches_rows.append(
                {
                    "id": m.id,
                    "competition_id": m.competition_id,
                    "round_number": m.round_number,
                    "home_team_id": m.home_team_id,
                    "away_team_id": m.away_team_id,
                    "home_abbr": ht.abbr if ht else "HOM",
                    "away_abbr": at.abbr if at else "AWY",
                    "home_name": ht.full_name if ht else "",
                    "away_name": at.full_name if at else "",
                    "home_crest_url": crest_map.get(m.home_team_id),
                    "away_crest_url": crest_map.get(m.away_team_id),
                    "status": m.status,
                    "seed": m.seed,
                    "home_score": m.home_score,
                    "away_score": m.away_score,
                    "pen_home": m.pen_home,
                    "pen_away": m.pen_away,
                    "stats_summary_json": m.stats_summary_json,
                    "applied_at": m.applied_at,
                }
            )

    top_players = []
    if team_map:
        all_p = (
            await db.execute(
                select(Player)
                .where(Player.team_id.in_(list(team_map.keys())))
                .order_by(Player.gls.desc(), Player.ass.desc(), Player.rat_avg.desc())
                .limit(15)
            )
        ).scalars().all()
        for p in all_p:
            t = team_map.get(p.team_id)
            top_players.append(
                {
                    "player_id": p.id,
                    "name": p.name,
                    "team_abbr": t.abbr if t else "",
                    "crest_url": crest_map.get(p.team_id),
                    "gam": p.gam,
                    "gls": p.gls,
                    "ass": p.ass,
                    "rat_avg": p.rat_avg,
                    "dp": p.dp,
                }
            )

    groups_cfg = rules.get("groups") if isinstance(rules.get("groups"), dict) else None
    group_standings_rows: list[dict[str, Any]] = []
    if groups_cfg:
        tc_cfg = rules.get("tournament_config") if isinstance(rules.get("tournament_config"), dict) else {}
        group_standings_rows, _ = compute_group_standings(
            groups_cfg,
            raw_matches,
            team_map,
            crest_map,
            direct_qualifiers_per_group=int(tc_cfg.get("direct_qualifiers_per_group", 2)),
            playoff_qualifiers_per_group=int(tc_cfg.get("playoff_qualifiers_per_group", 0)),
        )

    return {
        "league": {
            "id": league.id,
            "name": league.name,
            "slug": league.slug,
            "rules_json": league.rules_json,
        },
        "competition_id": active_comp_id,
        "teams": [
            {
                "id": t.id,
                "league_id": t.league_id,
                "abbr": t.abbr,
                "full_name": t.full_name,
                "crest_url": crest_map.get(t.id),
                "manager_name": t.manager_name,
                "stadium_name": t.stadium_name,
                "manager_user_id": t.manager_user_id,
            }
            for t in teams
        ],
        "standings": standings_rows,
        "group_standings": group_standings_rows,
        "matches": matches_rows,
        "leaders": top_players,
    }


async def _load_scoped_league_and_comp(
    db: AsyncSession,
    league_id: str,
    comp_id: str,
    *,
    for_update: bool = False,
) -> tuple[League, Competition]:
    league_stmt = select(League).where(League.id == league_id)
    if for_update:
        league_stmt = league_stmt.with_for_update()
    league = (await db.execute(league_stmt)).scalar_one_or_none()
    if league is None:
        raise HTTPException(status_code=404, detail="Competición no encontrada.")
    comp_stmt = (
        select(Competition)
        .join(Season, Season.id == Competition.season_id)
        .where(Competition.id == comp_id, Season.league_id == league_id)
    )
    if for_update:
        comp_stmt = comp_stmt.with_for_update()
    comp = (await db.execute(comp_stmt)).scalar_one_or_none()
    if comp is None:
        raise HTTPException(status_code=404, detail="Fase de competición no encontrada.")
    return league, comp


@router.post("/{league_id}/competitions/{comp_id}/generate-schedule")
async def generate_schedule(
    league_id: str,
    comp_id: str,
    double_round: bool = True,
    format_override: str | None = Query(default=None),
    shuffle: bool | None = Query(default=None),
    draw_seed: int | None = Query(default=None),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    league, comp = await _load_scoped_league_and_comp(
        db, league_id, comp_id, for_update=True
    )

    teams, team_map = await _resolve_league_teams(db, league, comp_id)
    if len(teams) < 2:
        raise HTTPException(
            status_code=400,
            detail="Se necesitan al menos 2 equipos para generar el calendario o cuadro.",
        )

    existing = (
        await db.execute(select(Match).where(Match.competition_id == comp_id))
    ).scalars().first()
    if existing is not None:
        raise HTTPException(
            status_code=409, detail="Esta competición ya tiene partidos programados."
        )

    rules = league.rules_json if isinstance(league.rules_json, dict) else {}
    comp_format = format_override or rules.get("format") or comp.format or "LEAGUE_DOUBLE"
    if comp_format == "LEAGUE":
        comp_format = "LEAGUE_DOUBLE" if double_round else "LEAGUE_SINGLE"

    team_ids = [t.id for t in teams]
    matches_created = await _generate_competition_fixtures(
        db,
        league=league,
        comp=comp,
        team_ids=team_ids,
        comp_format=comp_format,
        group_size=int(rules.get("group_size", 4)),
        group_double_round=bool(rules.get("group_double_round", False)),
        knockout_double_leg=bool(rules.get("knockout_double_leg", False)),
        shuffle=shuffle,
        draw_seed=draw_seed,
        team_map=team_map,
    )
    await db.commit()
    updated_rules = league.rules_json if isinstance(league.rules_json, dict) else {}
    last_draw = updated_rules.get("last_draw") if isinstance(updated_rules.get("last_draw"), dict) else {}
    return {
        "matches_created": matches_created,
        "format": comp_format,
        "stage": last_draw.get("stage") or updated_rules.get("current_phase"),
        "shuffled": bool(last_draw.get("shuffled", False)),
        "draw_seed": last_draw.get("seed"),
        "ties": last_draw.get("ties", []),
        "byes": last_draw.get("byes", []),
        "groups": last_draw.get("groups"),
    }


@router.post("/{league_id}/competitions/{comp_id}/advance-stage")
async def advance_competition_stage(
    league_id: str,
    comp_id: str,
    shuffle: bool | None = Query(default=None),
    draw_seed: int | None = Query(default=None),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Advance a Cup/Tournament from Group Stage to Knockout or to the next Knockout round."""
    league, comp = await _load_scoped_league_and_comp(
        db, league_id, comp_id, for_update=True
    )

    matches = (
        await db.execute(
            select(Match)
            .where(Match.competition_id == comp_id)
            .order_by(Match.round_number, Match.id)
        )
    ).scalars().all()
    if not matches:
        raise HTTPException(
            status_code=400, detail="Aún no hay partidos generados en esta competición."
        )

    unplayed = [m for m in matches if m.status != "APPLIED"]
    if unplayed:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Faltan {len(unplayed)} partido(s) por simular antes de avanzar "
                "a la siguiente ronda."
            ),
        )

    rules = dict(league.rules_json) if isinstance(league.rules_json, dict) else {}
    comp_format = rules.get("format") or comp.format or "LEAGUE_DOUBLE"
    bracket_template = (
        rules.get("bracket_template") if isinstance(rules.get("bracket_template"), list) else []
    )
    rel_bracket_template = (
        rules.get("relegation_bracket_template")
        if isinstance(rules.get("relegation_bracket_template"), list)
        else []
    )
    is_regular_league_fmt = comp_format in ("LEAGUE_DOUBLE", "LEAGUE_SINGLE", "LEAGUE")
    if is_regular_league_fmt and not bracket_template and not rel_bracket_template:
        raise HTTPException(
            status_code=400,
            detail="El formato de liga regular no tiene rondas eliminatorias adicionales.",
        )

    max_round = max(m.round_number for m in matches)
    current_phase = str(rules.get("current_phase", ""))

    groups: dict[str, list[str]] = (
        rules.get("groups") if isinstance(rules.get("groups"), dict) else {}
    )
    _, team_map = await _resolve_league_teams(db, league, comp_id)
    group_rankings: dict[str, list[str]] = {}
    if groups:
        tc_cfg = (
            rules.get("tournament_config")
            if isinstance(rules.get("tournament_config"), dict)
            else {}
        )
        _, group_rankings = compute_group_standings(
            groups,
            matches,
            team_map,
            {},
            direct_qualifiers_per_group=int(tc_cfg.get("direct_qualifiers_per_group", 2)),
            playoff_qualifiers_per_group=int(tc_cfg.get("playoff_qualifiers_per_group", 0)),
        )

    def _tie_winner_from_games(tie_games: list[Match]) -> str:
        first = tie_games[0]
        team_a = first.home_team_id
        team_b = first.away_team_id
        goals_a = 0
        goals_b = 0
        away_goals_a = 0
        away_goals_b = 0
        winner_id: str | None = None
        for gm in tie_games:
            if gm.home_team_id == team_a:
                goals_a += int(gm.home_score)
                goals_b += int(gm.away_score)
                away_goals_b += int(gm.away_score)
            else:
                goals_a += int(gm.away_score)
                goals_b += int(gm.home_score)
                away_goals_a += int(gm.away_score)
            if gm.pen_home is not None and gm.pen_away is not None and gm.pen_home != gm.pen_away:
                winner_id = gm.home_team_id if gm.pen_home > gm.pen_away else gm.away_team_id
        if winner_id is None:
            if goals_a > goals_b:
                winner_id = team_a
            elif goals_b > goals_a:
                winner_id = team_b
            elif len(tie_games) >= 2 and away_goals_a != away_goals_b:
                winner_id = team_a if away_goals_a > away_goals_b else team_b
            else:
                digest = hashlib.sha256(
                    f"{first.competition_id}|{first.id}|{team_a}|{team_b}".encode()
                ).digest()
                winner_id = team_a if digest[0] % 2 == 0 else team_b
        return winner_id

    def _schedule_prefixed_stage(
        stage_def: dict[str, Any],
        *,
        round_base: int,
        stage_group_rankings: dict[str, list[str]],
        stage_tie_winners: dict[str, str],
        is_league_postseason: bool = False,
    ) -> tuple[int, list[str]]:
        double_leg = bool(stage_def.get("double_leg", False))
        stage_name = str(stage_def["stage_name"])
        created_cnt = 0
        qualifiers_list: list[str] = []
        extra_meta: dict[str, Any] = (
            {
                "is_postseason_playoff": True,
                "extra_time": not double_leg,
                "penalties": not double_leg,
            }
            if is_league_postseason
            else {}
        )
        for tie in stage_def.get("ties", []):
            t_code = str(tie.get("tie_code") or f"T-{tie.get('tie_index', 0)}")
            t_idx = int(tie.get("tie_index", 0))
            h_slot = tie.get("home_slot") or {}
            a_slot = tie.get("away_slot") or {}
            h_id = resolve_slot_team_id(
                h_slot, group_rankings=stage_group_rankings, tie_winners=stage_tie_winners
            )
            a_id = resolve_slot_team_id(
                a_slot, group_rankings=stage_group_rankings, tie_winners=stage_tie_winners
            )
            if h_id and a_id and h_id != a_id:
                qualifiers_list.extend([h_id, a_id])
                db.add(
                    Match(
                        competition_id=comp.id,
                        round_number=round_base + 1,
                        home_team_id=h_id,
                        away_team_id=a_id,
                        status="SCHEDULED",
                        stats_summary_json={
                            **extra_meta,
                            "stage": stage_name,
                            "leg": 1,
                            "total_legs": 2 if double_leg else 1,
                            "tie_index": t_idx,
                            "tie_code": t_code,
                            "home_slot_label": h_slot.get("label"),
                            "away_slot_label": a_slot.get("label"),
                        },
                    )
                )
                created_cnt += 1
                if double_leg:
                    db.add(
                        Match(
                            competition_id=comp.id,
                            round_number=round_base + 2,
                            home_team_id=a_id,
                            away_team_id=h_id,
                            status="SCHEDULED",
                            stats_summary_json={
                                **extra_meta,
                                "stage": stage_name,
                                "leg": 2,
                                "total_legs": 2,
                                "tie_index": t_idx,
                                "tie_code": t_code,
                                "home_slot_label": a_slot.get("label"),
                                "away_slot_label": h_slot.get("label"),
                            },
                        )
                    )
                    created_cnt += 1
            elif h_id or a_id:
                lone = h_id or a_id
                if lone:
                    stage_tie_winners[t_code] = lone
                    qualifiers_list.append(lone)
        return created_cnt, qualifiers_list

    # Regular League post-season path (Stepped Promotion Playoff & optional Permanence Playoff)
    if is_regular_league_fmt:
        raw_standings = (
            await db.execute(
                select(Standing)
                .where(Standing.competition_id == comp.id)
                .order_by(
                    Standing.points.desc(),
                    Standing.gd.desc(),
                    Standing.gf.desc(),
                    Standing.team_id.asc(),
                )
            )
        ).scalars().all()
        league_rankings = [st.team_id for st in raw_standings]
        league_group_rankings = {"Liga Regular": league_rankings}
        tie_winners: dict[str, str] = dict(rules.get("resolved_tie_winners") or {})

        postseason_matches = [
            m
            for m in matches
            if isinstance(m.stats_summary_json, dict)
            and m.stats_summary_json.get("is_postseason_playoff")
        ]
        ties_by_code: dict[str, list[Match]] = {}
        for idx, pm in enumerate(postseason_matches):
            pmeta = pm.stats_summary_json if isinstance(pm.stats_summary_json, dict) else {}
            code = str(pmeta.get("tie_code") or f"T-{pmeta.get('tie_index', idx)}")
            ties_by_code.setdefault(code, []).append(pm)

        for code, gm_list in ties_by_code.items():
            tie_winners[code] = _tie_winner_from_games(
                sorted(gm_list, key=lambda x: x.round_number)
            )
        rules["resolved_tie_winners"] = tie_winners

        # Track Permanence winners & losers if relegation_bracket_template ties completed
        if rel_bracket_template:
            perm_w: list[str] = []
            perm_l: list[str] = []
            for stg in rel_bracket_template:
                for tie in stg.get("ties", []):
                    t_code = str(tie.get("tie_code") or "")
                    gm_list = ties_by_code.get(t_code, [])
                    if gm_list:
                        w_id = tie_winners.get(t_code)
                        if w_id:
                            perm_w.append(w_id)
                            other = (
                                gm_list[0].away_team_id
                                if gm_list[0].home_team_id == w_id
                                else gm_list[0].home_team_id
                            )
                            if other not in perm_l:
                                perm_l.append(other)
            if perm_w:
                rules["permanence_winner_team_ids"] = perm_w
                rules["permanence_loser_team_ids"] = perm_l

        step_idx = (
            int(rules["postseason_step_idx"]) + 1
            if "postseason_step_idx" in rules
            else (0 if not postseason_matches else 1)
        )
        next_promo = bracket_template[step_idx] if step_idx < len(bracket_template) else None
        next_rel = rel_bracket_template[step_idx] if step_idx < len(rel_bracket_template) else None

        if next_promo is None and next_rel is None:
            po_winner_id = None
            if bracket_template and bracket_template[-1].get("ties"):
                fin_code = str(bracket_template[-1]["ties"][-1].get("tie_code") or "")
                po_winner_id = tie_winners.get(fin_code)
                if po_winner_id:
                    rules["playoff_winner_team_id"] = po_winner_id
            rules["current_phase"] = "Finalizada"
            league.rules_json = rules
            await db.commit()
            return {
                "stage": "Finalizada",
                "matches_created": 0,
                "playoff_winner_team_id": po_winner_id,
            }

        total_created = 0
        all_qualifiers: list[str] = []
        stage_names: list[str] = []
        any_single_leg = False
        for target_stg in (next_promo, next_rel):
            if target_stg is None:
                continue
            if not bool(target_stg.get("double_leg", False)):
                any_single_leg = True
            stage_names.append(str(target_stg["stage_name"]))
            c_cnt, c_quals = _schedule_prefixed_stage(
                target_stg,
                round_base=max_round,
                stage_group_rankings=league_group_rankings,
                stage_tie_winners=tie_winners,
                is_league_postseason=True,
            )
            total_created += c_cnt
            for q in c_quals:
                if q not in all_qualifiers:
                    all_qualifiers.append(q)

        phase_label = " · ".join(stage_names)
        rules["postseason_step_idx"] = step_idx
        rules["current_phase"] = phase_label
        rules["current_byes"] = []
        comp.extra_time_enabled = any_single_leg
        comp.penalties_enabled = any_single_leg
        league.rules_json = rules
        await db.commit()
        return {
            "stage": phase_label,
            "matches_created": total_created,
            "qualifiers": all_qualifiers,
        }

    # Prefixed World-Cup / Champions-style bracket path when bracket_template is present
    if comp_format == "GROUPS_THEN_KNOCKOUT" and bracket_template:
        tie_winners: dict[str, str] = dict(rules.get("resolved_tie_winners") or {})
        target_stage: dict[str, Any] | None = None

        if current_phase == "Fase de Grupos":
            if not groups:
                raise HTTPException(status_code=400, detail="No se encontraron grupos definidos.")
            target_stage = bracket_template[0]
        else:
            latest_meta = (
                matches[-1].stats_summary_json
                if isinstance(matches[-1].stats_summary_json, dict)
                else {}
            )
            latest_stage = str(latest_meta.get("stage", current_phase))
            stage_matches = [
                m
                for m in matches
                if isinstance(m.stats_summary_json, dict)
                and m.stats_summary_json.get("stage") == latest_stage
            ]
            if not stage_matches:
                stage_matches = [m for m in matches if m.round_number == max_round]

            stage_idx = next(
                (i for i, st in enumerate(bracket_template) if st.get("stage_name") == latest_stage),
                -1,
            )
            ties_by_code: dict[str, list[Match]] = {}
            for idx, m in enumerate(stage_matches):
                meta = m.stats_summary_json if isinstance(m.stats_summary_json, dict) else {}
                code = str(meta.get("tie_code") or f"T-{meta.get('tie_index', idx)}")
                ties_by_code.setdefault(code, []).append(m)

            latest_winners: list[str] = []
            for code, gm_list in ties_by_code.items():
                w_id = _tie_winner_from_games(sorted(gm_list, key=lambda x: x.round_number))
                tie_winners[code] = w_id
                latest_winners.append(w_id)

            rules["resolved_tie_winners"] = tie_winners
            if 0 <= stage_idx and stage_idx + 1 < len(bracket_template):
                target_stage = bracket_template[stage_idx + 1]
            elif stage_idx == len(bracket_template) - 1 or len(latest_winners) <= 1:
                champion_id = latest_winners[0] if latest_winners else None
                rules["current_phase"] = "Finalizada"
                rules["champion_team_id"] = champion_id
                league.rules_json = rules
                await db.commit()
                return {
                    "stage": "Finalizada",
                    "matches_created": 0,
                    "champion_team_id": champion_id,
                }

        if target_stage is not None:
            double_leg = bool(target_stage.get("double_leg", False))
            stage_name = str(target_stage["stage_name"])
            rules["current_phase"] = stage_name
            rules["current_byes"] = []
            comp.extra_time_enabled = not double_leg
            comp.penalties_enabled = not double_leg

            created, qualifiers = _schedule_prefixed_stage(
                target_stage,
                round_base=max_round,
                stage_group_rankings=group_rankings,
                stage_tie_winners=tie_winners,
                is_league_postseason=False,
            )

            rules["resolved_tie_winners"] = tie_winners
            league.rules_json = rules
            await db.commit()
            return {
                "stage": stage_name,
                "matches_created": created,
                "qualifiers": qualifiers,
            }

    tc_stage = (
        rules.get("tournament_config")
        if isinstance(rules.get("tournament_config"), dict)
        else {}
    )
    should_shuffle_ko = (
        shuffle
        if shuffle is not None
        else (
            rules.get("draw_mode") == "RANDOM_DRAW"
            or tc_stage.get("draw_mode") == "RANDOM_DRAW"
        )
    )

    # Fallback / pure knockout progression (also respects custom knockout_rounds if defined)
    if comp_format == "GROUPS_THEN_KNOCKOUT" and current_phase == "Fase de Grupos":
        if not groups:
            raise HTTPException(status_code=400, detail="No se encontraron grupos definidos.")

        g_names = sorted(group_rankings.keys())
        pairings: list[tuple[str, str]] = []
        if len(g_names) == 1:
            top = group_rankings[g_names[0]][:2]
            if len(top) >= 2:
                pairings.append((top[0], top[1]))
        else:
            for i in range(0, len(g_names), 2):
                if i + 1 < len(g_names):
                    ga = group_rankings[g_names[i]]
                    gb = group_rankings[g_names[i + 1]]
                    if len(ga) >= 2 and len(gb) >= 2:
                        pairings.append((ga[0], gb[1]))
                        pairings.append((gb[0], ga[1]))
                    elif ga and gb:
                        pairings.append((ga[0], gb[0]))
                else:
                    ga = group_rankings[g_names[i]]
                    if len(ga) >= 2:
                        pairings.append((ga[0], ga[1]))

        used_seed_g: int | None = None
        if should_shuffle_ko and len(pairings) >= 2:
            used_seed_g = draw_seed if draw_seed is not None else secrets.randbelow(1_000_000)
            flat_qual = [tid for pair in pairings for tid in pair]
            random.Random(used_seed_g).shuffle(flat_qual)
            pairings = [(flat_qual[i], flat_qual[i + 1]) for i in range(0, len(flat_qual) - 1, 2)]

        double_leg = bool(rules.get("knockout_double_leg", False))
        stage_name = _knockout_stage_name(len(pairings) * 2)
        rules["current_phase"] = stage_name
        rules["current_byes"] = []
        comp.extra_time_enabled = not double_leg
        comp.penalties_enabled = not double_leg

        created = 0
        for t_idx, (h_id, a_id) in enumerate(pairings):
            db.add(
                Match(
                    competition_id=comp.id,
                    round_number=max_round + 1,
                    home_team_id=h_id,
                    away_team_id=a_id,
                    status="SCHEDULED",
                    stats_summary_json={
                        "stage": stage_name,
                        "leg": 1,
                        "total_legs": 2 if double_leg else 1,
                        "tie_index": t_idx,
                    },
                )
            )
            created += 1
            if double_leg:
                db.add(
                    Match(
                        competition_id=comp.id,
                        round_number=max_round + 2,
                        home_team_id=a_id,
                        away_team_id=h_id,
                        status="SCHEDULED",
                        stats_summary_json={
                            "stage": stage_name,
                            "leg": 2,
                            "total_legs": 2,
                            "tie_index": t_idx,
                        },
                    )
                )
                created += 1

        ties_summary, _ = _summarize_draw_ties(pairings, [], team_map)
        rules["last_draw"] = {
            "stage": stage_name,
            "seed": used_seed_g,
            "shuffled": bool(should_shuffle_ko and len(pairings) >= 2),
            "ties": ties_summary,
            "byes": [],
            "groups": None,
        }
        league.rules_json = rules
        await db.commit()
        return {
            "stage": stage_name,
            "matches_created": created,
            "qualifiers": [tid for pair in pairings for tid in pair],
            "shuffled": bool(should_shuffle_ko and len(pairings) >= 2),
            "draw_seed": used_seed_g,
            "ties": ties_summary,
            "byes": [],
        }

    # Advance from current Knockout stage to next Knockout stage
    latest_match_meta = (
        matches[-1].stats_summary_json
        if isinstance(matches[-1].stats_summary_json, dict)
        else {}
    )
    latest_stage = str(latest_match_meta.get("stage", current_phase))
    stage_matches = [
        m
        for m in matches
        if isinstance(m.stats_summary_json, dict)
        and m.stats_summary_json.get("stage") == latest_stage
    ]
    if not stage_matches:
        stage_matches = [m for m in matches if m.round_number == max_round]

    ties: dict[int, list[Match]] = {}
    for idx, m in enumerate(stage_matches):
        meta = m.stats_summary_json if isinstance(m.stats_summary_json, dict) else {}
        t_idx = int(meta.get("tie_index", idx))
        ties.setdefault(t_idx, []).append(m)

    winners: list[str] = []
    for t_idx in sorted(ties.keys()):
        tie_games = sorted(ties[t_idx], key=lambda x: x.round_number)
        winners.append(_tie_winner_from_games(tie_games))

    for bye_tid in rules.get("current_byes", []):
        if isinstance(bye_tid, str) and bye_tid not in winners:
            winners.append(bye_tid)

    if len(winners) <= 1:
        champion_id = winners[0] if winners else None
        rules["current_phase"] = "Finalizada"
        rules["champion_team_id"] = champion_id
        league.rules_json = rules
        await db.commit()
        return {
            "stage": "Finalizada",
            "matches_created": 0,
            "champion_team_id": champion_id,
        }

    ko_rounds = rules.get("knockout_rounds") if isinstance(rules.get("knockout_rounds"), list) else []
    cur_ko_idx = next(
        (i for i, kr in enumerate(ko_rounds) if str(kr.get("name")) == latest_stage),
        -1,
    )
    next_ko_idx = cur_ko_idx + 1 if 0 <= cur_ko_idx and cur_ko_idx + 1 < len(ko_rounds) else -1
    next_ko_def = ko_rounds[next_ko_idx] if next_ko_idx >= 0 else None

    if next_ko_def is not None:
        next_stage = str(next_ko_def.get("name") or _knockout_stage_name(len(winners)))
        double_leg = bool(next_ko_def.get("double_leg", False))
    else:
        double_leg = (
            comp_format == "KNOCKOUT_DOUBLE"
            or (
                comp_format == "GROUPS_THEN_KNOCKOUT"
                and bool(rules.get("knockout_double_leg", False))
            )
        )
        if len(winners) == 2 and comp_format != "KNOCKOUT_DOUBLE":
            double_leg = False
        next_stage = _knockout_stage_name(len(winners))

    usable_winners = list(winners)
    used_seed_ko: int | None = None
    if should_shuffle_ko and len(usable_winners) >= 2:
        used_seed_ko = draw_seed if draw_seed is not None else secrets.randbelow(1_000_000)
        random.Random(used_seed_ko).shuffle(usable_winners)

    tie_pairs, next_byes = _split_knockout_ties_and_byes(usable_winners, ko_rounds, next_ko_idx)

    rules["current_phase"] = next_stage
    rules["current_byes"] = next_byes
    comp.extra_time_enabled = not double_leg
    comp.penalties_enabled = not double_leg

    created = 0
    for t_idx, (h_id, a_id) in enumerate(tie_pairs):
        db.add(
            Match(
                competition_id=comp.id,
                round_number=max_round + 1,
                home_team_id=h_id,
                away_team_id=a_id,
                status="SCHEDULED",
                stats_summary_json={
                    "stage": next_stage,
                    "leg": 1,
                    "total_legs": 2 if double_leg else 1,
                    "tie_index": t_idx,
                },
            )
        )
        created += 1
        if double_leg:
            db.add(
                Match(
                    competition_id=comp.id,
                    round_number=max_round + 2,
                    home_team_id=a_id,
                    away_team_id=h_id,
                    status="SCHEDULED",
                    stats_summary_json={
                        "stage": next_stage,
                        "leg": 2,
                        "total_legs": 2,
                        "tie_index": t_idx,
                    },
                )
            )
            created += 1

    ties_summary, byes_summary = _summarize_draw_ties(tie_pairs, next_byes, team_map)
    rules["last_draw"] = {
        "stage": next_stage,
        "seed": used_seed_ko,
        "shuffled": bool(should_shuffle_ko and len(usable_winners) >= 2),
        "ties": ties_summary,
        "byes": byes_summary,
        "groups": None,
    }
    league.rules_json = rules
    await db.commit()
    return {
        "stage": next_stage,
        "matches_created": created,
        "qualifiers": winners,
        "shuffled": bool(should_shuffle_ko and len(usable_winners) >= 2),
        "draw_seed": used_seed_ko,
        "ties": ties_summary,
        "byes": byes_summary,
    }


@router.post("/{league_id}/competitions/{comp_id}/rounds/manual", status_code=status.HTTP_201_CREATED)
async def create_manual_round(
    league_id: str,
    comp_id: str,
    payload: ManualRoundCreateRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Manually schedule one matchday or knockout round (supports single or double leg)."""
    league, comp = await _load_scoped_league_and_comp(db, league_id, comp_id)

    _, team_map = await _resolve_league_teams(db, league, comp_id)
    referenced_ids = {tid for item in payload.matches for tid in (item.home_team_id, item.away_team_id)}
    extra_db_teams = (
        await db.execute(select(Team).where(Team.id.in_(list(referenced_ids))))
    ).scalars().all()
    for t in extra_db_teams:
        team_map[t.id] = t

    for idx, item in enumerate(payload.matches):
        if item.home_team_id == item.away_team_id:
            raise HTTPException(
                status_code=422,
                detail=f"Cruce {idx + 1}: un equipo no puede jugar contra sí mismo.",
            )
        if item.home_team_id not in team_map or item.away_team_id not in team_map:
            raise HTTPException(
                status_code=404,
                detail=f"Cruce {idx + 1}: uno de los equipos seleccionados no existe.",
            )
        # Ensure standings rows exist for participating teams
        for tid in (item.home_team_id, item.away_team_id):
            st_row = (
                await db.execute(
                    select(Standing).where(
                        Standing.competition_id == comp_id, Standing.team_id == tid
                    )
                )
            ).scalar_one_or_none()
            if st_row is None:
                db.add(
                    Standing(
                        competition_id=comp.id,
                        team_id=tid,
                        played=0,
                        won=0,
                        drawn=0,
                        lost=0,
                        gf=0,
                        ga=0,
                        gd=0,
                        points=0,
                        form_last_5="",
                    )
                )

    existing_rounds = (
        await db.execute(select(Match.round_number).where(Match.competition_id == comp_id))
    ).scalars().all()
    target_round = payload.round_number or ((max(existing_rounds) + 1) if existing_rounds else 1)

    stage_name = payload.stage_name.strip()
    is_knockout_stage = stage_name not in ("Fase de Grupos", "Liga Regular")
    rules = dict(league.rules_json) if isinstance(league.rules_json, dict) else {}
    rules["current_phase"] = stage_name
    if is_knockout_stage:
        comp.extra_time_enabled = not payload.double_leg
        comp.penalties_enabled = not payload.double_leg
    else:
        comp.extra_time_enabled = False
        comp.penalties_enabled = False

    created = 0
    for idx, item in enumerate(payload.matches):
        grp = item.group_name or payload.group_name
        meta_leg1: dict[str, Any] = {
            "stage": stage_name,
            "manual": True,
            "leg": 1,
            "total_legs": 2 if payload.double_leg else 1,
            "tie_index": idx,
        }
        if grp:
            meta_leg1["group"] = grp
        if item.tie_code:
            meta_leg1["tie_code"] = item.tie_code

        db.add(
            Match(
                competition_id=comp.id,
                round_number=target_round,
                home_team_id=item.home_team_id,
                away_team_id=item.away_team_id,
                status="SCHEDULED",
                stats_summary_json=meta_leg1,
            )
        )
        created += 1

        if payload.double_leg:
            meta_leg2 = {
                **meta_leg1,
                "leg": 2,
            }
            db.add(
                Match(
                    competition_id=comp.id,
                    round_number=target_round + 1,
                    home_team_id=item.away_team_id,
                    away_team_id=item.home_team_id,
                    status="SCHEDULED",
                    stats_summary_json=meta_leg2,
                )
            )
            created += 1

    league.rules_json = rules
    await db.commit()
    return {
        "round_number": target_round,
        "stage_name": stage_name,
        "double_leg": payload.double_leg,
        "matches_created": created,
    }


@router.delete("/{league_id}/competitions/{comp_id}/matches/{match_id}")
async def delete_scheduled_match(
    league_id: str,
    comp_id: str,
    match_id: str,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Delete an unplayed (SCHEDULED) match so the admin can adjust manual rounds safely."""
    await _load_scoped_league_and_comp(db, league_id, comp_id)
    match = (
        await db.execute(
            select(Match).where(Match.id == match_id, Match.competition_id == comp_id)
        )
    ).scalar_one_or_none()
    if match is None:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")
    if match.status != "SCHEDULED":
        raise HTTPException(
            status_code=409,
            detail="Solo se pueden eliminar partidos pendientes (SCHEDULED) que aún no se han simulado.",
        )
    await db.delete(match)
    await db.commit()
    return {"deleted_match_id": match_id}


_CLASSIC_6_POS_SET = {"GK", "DF", "DM", "MF", "AM", "FW"}


async def _load_league_primary_comp(
    db: AsyncSession, league_id: str
) -> tuple[League, list[Competition]]:
    league = (await db.execute(select(League).where(League.id == league_id))).scalar_one_or_none()
    if league is None:
        raise HTTPException(status_code=404, detail="Competición/liga no encontrada.")
    seasons = (
        await db.execute(select(Season).where(Season.league_id == league.id))
    ).scalars().all()
    comps: list[Competition] = []
    if seasons:
        season_ids = [s.id for s in seasons]
        comps = list(
            (
                await db.execute(
                    select(Competition).where(Competition.season_id.in_(season_ids))
                )
            ).scalars().all()
        )
    return league, comps


async def _build_league_settings_payload(
    db: AsyncSession, league: League, comps: list[Competition]
) -> dict[str, Any]:
    primary_comp = comps[0] if comps else None
    extra_time = bool(primary_comp.extra_time_enabled) if primary_comp else False
    penalties = bool(primary_comp.penalties_enabled) if primary_comp else False
    rules = rules_from_json(
        league.rules_json if isinstance(league.rules_json, dict) else {},
        extra_time=extra_time,
        penalties=penalties,
    )
    if league.tactic_set_id:
        ts = (
            await db.execute(select(TacticSet).where(TacticSet.id == league.tactic_set_id))
        ).scalar_one_or_none()
        matrix = (
            deserialize_tactics_matrix(ts.tactics_json, rules.engine_mode)
            if ts is not None
            else default_tactics_matrix_for_mode(rules.engine_mode)
        )
    else:
        matrix = default_tactics_matrix_for_mode(rules.engine_mode)

    return {
        "league_id": league.id,
        "league_name": league.name,
        "competition_id": primary_comp.id if primary_comp else None,
        "extra_time_enabled": extra_time,
        "penalties_enabled": penalties,
        "rules": rules_to_settings_dict(rules),
        "tactics": serialize_tactics_matrix(matrix),
        "has_custom_tactic_set": bool(league.tactic_set_id),
    }


def _merge_simulator_rules_json(
    existing_rules: dict[str, Any] | None,
    sim_rules_dict: dict[str, Any],
) -> dict[str, Any]:
    merged = dict(existing_rules) if isinstance(existing_rules, dict) else {}
    fp = dict(sim_rules_dict.get("formation_policy") or {})
    merged.update(sim_rules_dict)
    merged["max_bench"] = int(fp.get("max_bench", 12))
    merged["formation_policy"] = fp
    return merged


async def _upsert_league_tactic_set(
    db: AsyncSession, league: League, serialized_tactics: dict[str, Any]
) -> str:
    owned_name = f"tactics-{league.id}"
    ts = (
        await db.execute(select(TacticSet).where(TacticSet.name == owned_name))
    ).scalar_one_or_none()
    if ts is None:
        ts = TacticSet(name=owned_name, tactics_json=serialized_tactics)
        db.add(ts)
        await db.flush()
    else:
        ts.tactics_json = serialized_tactics
    return ts.id


@router.get("/{league_id}/settings")
async def get_league_simulator_settings(
    league_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return full hydrated simulator configuration and tactic matrix for a competition."""
    league, comps = await _load_league_primary_comp(db, league_id)
    return await _build_league_settings_payload(db, league, comps)


@router.put("/{league_id}/settings")
async def update_league_simulator_settings(
    league_id: str,
    payload: SimulatorSettingsUpdateRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Persist full simulator rules, formation policy, AB rules, and custom tactics."""
    league, comps = await _load_league_primary_comp(db, league_id)

    sim_dict = payload.rules.model_dump()
    fp_dict = dict(sim_dict["formation_policy"])
    engine_mode = str(sim_dict["engine_mode"]).upper()
    allowed_raw = fp_dict.get("allowed_positions")

    if engine_mode == "LEGACY":
        if allowed_raw is None or len(allowed_raw) == 0:
            fp_dict["allowed_positions"] = ["GK", "DF", "DM", "MF", "AM", "FW"]
        elif not set(allowed_raw).issubset(_CLASSIC_6_POS_SET):
            invalid = sorted(set(allowed_raw) - _CLASSIC_6_POS_SET)
            raise HTTPException(
                status_code=422,
                detail=(
                    f"El modo LEGACY solo admite las 6 posiciones clásicas (GK, DF, DM, MF, AM, FW); "
                    f"no válidas: {', '.join(invalid)}."
                ),
            )
    else:
        if allowed_raw is None or len(allowed_raw) == 0:
            fp_dict["allowed_positions"] = [p.value for p in Position]

    sim_dict["formation_policy"] = fp_dict
    sim_dict["max_bench"] = int(fp_dict["max_bench"])

    serialized_tactics: dict[str, Any] | None = None
    if not payload.reset_tactics_to_default and payload.tactics is not None:
        try:
            matrix = deserialize_tactics_matrix(payload.tactics.model_dump(), engine_mode)
            serialized_tactics = serialize_tactics_matrix(matrix)
        except (ValueError, KeyError) as exc:
            raise HTTPException(
                status_code=422, detail=f"Matriz táctica inválida: {exc}"
            ) from exc

    target_leagues = [league]
    if payload.apply_to_all_leagues:
        all_leagues = (await db.execute(select(League))).scalars().all()
        target_leagues = list(all_leagues)

    for target_lg in target_leagues:
        target_lg.rules_json = _merge_simulator_rules_json(target_lg.rules_json, sim_dict)
        if payload.reset_tactics_to_default:
            target_lg.tactic_set_id = None
        elif serialized_tactics is not None:
            target_lg.tactic_set_id = await _upsert_league_tactic_set(
                db, target_lg, serialized_tactics
            )

    if payload.extra_time_enabled is not None or payload.penalties_enabled is not None:
        target_comps = comps
        if payload.apply_to_all_leagues:
            target_league_ids = [t_lg.id for t_lg in target_leagues]
            target_comps = list(
                (
                    await db.execute(
                        select(Competition)
                        .join(Season, Season.id == Competition.season_id)
                        .where(Season.league_id.in_(target_league_ids))
                    )
                )
                .scalars()
                .all()
            )
        for comp in target_comps:
            if payload.extra_time_enabled is not None:
                comp.extra_time_enabled = payload.extra_time_enabled
            if payload.penalties_enabled is not None:
                comp.penalties_enabled = payload.penalties_enabled

    await db.commit()
    await db.refresh(league)
    return await _build_league_settings_payload(db, league, comps)
