"""Team, squad roster, and exact 31-column .txt export endpoints."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any, Literal

from esms_api.auth.security import require_admin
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
    Team,
    User,
)
from esms_api.db.session import get_db
from esms_api.schemas import (
    BulkTeamsFromTransfermarktRequest,
    PlayerPublic,
    TeamCreateRequest,
    TeamFromTransfermarktRequest,
    TeamMoveRequest,
    TeamUpdateRequest,
    TransfermarktClubSearchItemPublic,
    TransfermarktClubSearchResponse,
    TransfermarktCompetitionPreviewResponse,
    TransfermarktDivisionClubPublic,
    TransfermarktPlayerPreviewPublic,
    TransfermarktPreviewRequest,
    TransfermarktPreviewResponse,
)
from esms_api.services.match_application_service import orm_player_to_engine
from esms_api.services.transfermarkt_service import (
    TransfermarktError,
    TransfermarktSquadPreview,
    build_roster_sort_key,
    build_transfermarkt_crest_url,
    fetch_transfermarkt_competition_preview,
    fetch_transfermarkt_squad_preview,
    fetch_transfermarkt_squads_batch,
    format_esms_player_name,
    infer_player_position_esms,
    parse_transfermarkt_club_url,
    search_transfermarkt_clubs,
)
from esms_importers import export_roster_txt
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api", tags=["teams"])


def remove_team_refs_from_rules(
    rules_json: dict[str, Any] | Any, removed_team_ids: set[str]
) -> tuple[dict[str, Any] | None, bool]:
    """Strip deleted or transferred team IDs from all competition rule structures."""
    if not isinstance(rules_json, dict) or not removed_team_ids:
        return None, False
    updated = dict(rules_json)
    changed = False

    if isinstance(updated.get("participant_team_ids"), list):
        filtered = [pid for pid in updated["participant_team_ids"] if pid not in removed_team_ids]
        if len(filtered) != len(updated["participant_team_ids"]):
            updated["participant_team_ids"] = filtered
            changed = True

    if isinstance(updated.get("groups"), dict):
        new_groups: dict[str, list[str]] = {}
        grp_changed = False
        for g_name, members in updated["groups"].items():
            if isinstance(members, list):
                kept = [pid for pid in members if pid not in removed_team_ids]
                if len(kept) != len(members):
                    grp_changed = True
                new_groups[g_name] = kept
            else:
                new_groups[g_name] = members
        if grp_changed:
            updated["groups"] = new_groups
            changed = True

    if isinstance(updated.get("current_byes"), list):
        filtered_byes = [pid for pid in updated["current_byes"] if pid not in removed_team_ids]
        if len(filtered_byes) != len(updated["current_byes"]):
            updated["current_byes"] = filtered_byes
            changed = True

    if isinstance(updated.get("resolved_tie_winners"), dict):
        filtered_ties = {
            k: v
            for k, v in updated["resolved_tie_winners"].items()
            if v not in removed_team_ids
        }
        if len(filtered_ties) != len(updated["resolved_tie_winners"]):
            updated["resolved_tie_winners"] = filtered_ties
            changed = True

    if isinstance(updated.get("team_crests"), dict):
        new_crests = {
            k: v for k, v in updated["team_crests"].items() if k not in removed_team_ids
        }
        if len(new_crests) != len(updated["team_crests"]):
            updated["team_crests"] = new_crests
            changed = True

    for winner_key in (
        "champion_team_id",
        "playoff_winner_team_id",
        "permanence_winner_team_id",
        "permanence_loser_team_id",
    ):
        if updated.get(winner_key) in removed_team_ids:
            updated[winner_key] = None
            changed = True
    for list_key in ("permanence_saved_team_ids", "permanence_relegated_team_ids"):
        if isinstance(updated.get(list_key), list):
            kept_list = [pid for pid in updated[list_key] if pid not in removed_team_ids]
            if len(kept_list) != len(updated[list_key]):
                updated[list_key] = kept_list
                changed = True

    return (updated if changed else None), changed


async def _validate_manager_user_id(db: AsyncSession, raw_uid: str | None) -> str | None:
    clean_uid = (raw_uid or "").strip() or None
    if clean_uid is None:
        return None
    exists = (await db.execute(select(User.id).where(User.id == clean_uid))).scalar_one_or_none()
    if exists is None:
        raise HTTPException(
            status_code=422, detail=f"manager_user_id '{clean_uid}' no existe."
        )
    return clean_uid


async def resolve_team_crests(
    db: AsyncSession, team_ids: list[str]
) -> dict[str, str | None]:
    """Resolve official club crest URLs for a list of teams from Team rows, League rules, or player metadata."""
    if not team_ids:
        return {}
    crest_map: dict[str, str | None] = {tid: None for tid in team_ids}

    team_crest_rows = (
        await db.execute(select(Team.id, Team.crest_url).where(Team.id.in_(team_ids)))
    ).all()
    for tid, t_crest in team_crest_rows:
        if isinstance(t_crest, str) and t_crest.strip():
            crest_map[tid] = t_crest.strip()

    if all(crest_map.values()):
        return crest_map

    leagues = (await db.execute(select(League))).scalars().all()
    for lg in leagues:
        if isinstance(lg.rules_json, dict):
            tc = lg.rules_json.get("team_crests")
            if isinstance(tc, dict):
                for tid, url in tc.items():
                    if tid in crest_map and not crest_map[tid] and isinstance(url, str) and url:
                        crest_map[tid] = url

    missing = [tid for tid, url in crest_map.items() if not url]
    if missing:
        rows = (
            await db.execute(
                select(Player.team_id, Player.legacy_meta_json).where(
                    Player.team_id.in_(missing)
                )
            )
        ).all()
        for tid, meta in rows:
            if crest_map.get(tid):
                continue
            if isinstance(meta, dict):
                explicit = meta.get("crest_url")
                if isinstance(explicit, str) and explicit:
                    crest_map[tid] = explicit
                    continue
                src = meta.get("source_url")
                if isinstance(src, str) and src:
                    derived = build_transfermarkt_crest_url(source_url=src)
                    if derived:
                        crest_map[tid] = derived

    return crest_map


async def _attach_team_to_standings(db: AsyncSession, league_id: str, team_id: str) -> None:
    """Attach newly created or transferred team to all competition standings in the league."""
    seasons = (await db.execute(select(Season).where(Season.league_id == league_id))).scalars().all()
    for season in seasons:
        comps = (
            await db.execute(select(Competition).where(Competition.season_id == season.id))
        ).scalars().all()
        for comp in comps:
            existing = (
                await db.execute(
                    select(Standing).where(
                        Standing.competition_id == comp.id, Standing.team_id == team_id
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                db.add(
                    Standing(
                        competition_id=comp.id,
                        team_id=team_id,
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


@router.get("/teams")
async def list_all_teams(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    """List all teams across all leagues/competitions with squad counts."""
    teams = (await db.execute(select(Team).order_by(Team.abbr, Team.full_name))).scalars().all()
    leagues = (await db.execute(select(League))).scalars().all()
    league_map = {lg.id: lg for lg in leagues}

    counts_rows = (
        await db.execute(
            select(Player.team_id, func.count(Player.id)).group_by(Player.team_id)
        )
    ).all()
    counts_map = {row[0]: int(row[1]) for row in counts_rows}
    crest_map = await resolve_team_crests(db, [t.id for t in teams])

    return [
        {
            "id": t.id,
            "abbr": t.abbr,
            "full_name": t.full_name,
            "crest_url": crest_map.get(t.id),
            "manager_name": t.manager_name,
            "stadium_name": t.stadium_name,
            "league_id": t.league_id,
            "league_name": league_map[t.league_id].name if t.league_id in league_map else "Sin Liga",
            "league_slug": league_map[t.league_id].slug if t.league_id in league_map else "",
            "manager_user_id": t.manager_user_id,
            "player_count": counts_map.get(t.id, 0),
        }
        for t in teams
    ]


@router.post("/teams/{team_id}/move")
async def move_team_between_leagues(
    team_id: str,
    payload: TeamMoveRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Promote, relegate, or transfer a team from its current competition to another."""
    team = (await db.execute(select(Team).where(Team.id == team_id))).scalar_one_or_none()
    if team is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado.")

    target_league = (
        await db.execute(select(League).where(League.id == payload.target_league_id))
    ).scalar_one_or_none()
    if target_league is None:
        raise HTTPException(status_code=404, detail="Competición de destino no encontrada.")

    target_rules = target_league.rules_json if isinstance(target_league.rules_json, dict) else {}
    if str(target_rules.get("competition_type") or "LEAGUE").upper() == "CUP":
        raise HTTPException(
            status_code=400,
            detail=(
                "Los ascensos y descensos solo afectan a las ligas, no a las copas. "
                "Para incluir equipos en una copa usa su selector de participantes."
            ),
        )

    old_league_id = team.league_id
    old_league = (
        await db.execute(select(League).where(League.id == old_league_id))
    ).scalar_one_or_none()
    old_rules = (
        old_league.rules_json
        if old_league is not None and isinstance(old_league.rules_json, dict)
        else {}
    )
    if (
        str(old_rules.get("competition_type") or "LEAGUE").upper() == "CUP"
        and payload.movement_type in ("PROMOTE", "RELEGATE")
    ):
        raise HTTPException(
            status_code=400,
            detail="Solo pueden ascender o descender equipos cuya competición sea una liga.",
        )

    if old_league_id == target_league.id:
        return {
            "team_id": team.id,
            "abbr": team.abbr,
            "full_name": team.full_name,
            "from_league_id": old_league_id,
            "to_league_id": target_league.id,
            "to_league_name": target_league.name,
            "movement_type": payload.movement_type,
        }

    dup = (
        await db.execute(
            select(Team).where(
                Team.league_id == target_league.id,
                func.upper(Team.abbr) == team.abbr.upper(),
                Team.id != team.id,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Ya existe un equipo con la abreviatura '{team.abbr}' "
                f"en '{target_league.name}'."
            ),
        )

    active_match = (
        await db.execute(
            select(Match.id).where(
                Match.status.in_(("QUEUED", "SIMULATING")),
                or_(Match.home_team_id == team.id, Match.away_team_id == team.id),
            )
        )
    ).scalar_one_or_none()
    if active_match is not None:
        raise HTTPException(
            status_code=409,
            detail="El equipo tiene un partido en cola o simulación activa y no puede moverse aún.",
        )

    # Remove from old domestic league standings and unplayed scheduled matches
    old_seasons = (
        await db.execute(select(Season).where(Season.league_id == old_league_id))
    ).scalars().all()
    old_season_ids = [s.id for s in old_seasons]
    if old_season_ids:
        old_comps = (
            await db.execute(
                select(Competition).where(Competition.season_id.in_(old_season_ids))
            )
        ).scalars().all()
        old_comp_ids = [c.id for c in old_comps]
        if old_comp_ids:
            await db.execute(
                delete(Standing).where(
                    Standing.competition_id.in_(old_comp_ids),
                    Standing.team_id == team.id,
                )
            )
            scheduled_matches = (
                await db.execute(
                    select(Match).where(
                        Match.competition_id.in_(old_comp_ids),
                        Match.status == "SCHEDULED",
                        or_(Match.home_team_id == team.id, Match.away_team_id == team.id),
                    )
                )
            ).scalars().all()
            for sm in scheduled_matches:
                await db.delete(sm)

    if old_league is not None:
        cleaned_rules, changed = remove_team_refs_from_rules(old_league.rules_json, {team.id})
        if changed and cleaned_rules is not None:
            old_league.rules_json = cleaned_rules

    team.league_id = target_league.id
    await db.flush()
    await _attach_team_to_standings(db, target_league.id, team.id)
    await db.commit()
    return {
        "team_id": team.id,
        "abbr": team.abbr,
        "full_name": team.full_name,
        "from_league_id": old_league_id,
        "to_league_id": target_league.id,
        "to_league_name": target_league.name,
        "movement_type": payload.movement_type,
    }


@router.patch("/teams/{team_id}")
async def update_team(
    team_id: str,
    payload: TeamUpdateRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Update a team's short name (abbr) and/or full name safely."""
    team = (await db.execute(select(Team).where(Team.id == team_id))).scalar_one_or_none()
    if team is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado.")

    old_abbr = team.abbr

    if payload.abbr is not None:
        cleaned_abbr = payload.abbr.strip().upper()
        if not re.fullmatch(r"[A-Za-z0-9_-]{2,16}", cleaned_abbr):
            raise HTTPException(
                status_code=422,
                detail=(
                    "El nombre corto (abreviatura) debe tener entre 2 y 16 "
                    "caracteres alfanuméricos sin espacios."
                ),
            )

        dup_in_league = (
            await db.execute(
                select(Team).where(
                    Team.league_id == team.league_id,
                    func.upper(Team.abbr) == cleaned_abbr,
                    Team.id != team.id,
                )
            )
        ).scalar_one_or_none()
        if dup_in_league is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Ya existe un equipo con el nombre corto '{cleaned_abbr}' en esta competición."
                ),
            )

        all_leagues = (await db.execute(select(League))).scalars().all()
        for lg in all_leagues:
            if not isinstance(lg.rules_json, dict):
                continue
            pids = lg.rules_json.get("participant_team_ids")
            if isinstance(pids, list) and team.id in pids:
                other_ids = [pid for pid in pids if pid != team.id]
                if other_ids:
                    dup_cup = (
                        await db.execute(
                            select(Team).where(
                                Team.id.in_(other_ids),
                                func.upper(Team.abbr) == cleaned_abbr,
                            )
                        )
                    ).scalar_one_or_none()
                    if dup_cup is not None:
                        raise HTTPException(
                            status_code=409,
                            detail=(
                                f"Ya existe otro equipo participante con el nombre corto "
                                f"'{cleaned_abbr}' en '{lg.name}'."
                            ),
                        )

        old_abbr = team.abbr
        team.abbr = cleaned_abbr
        if old_abbr != cleaned_abbr:
            team_match_ids = (
                await db.execute(
                    select(Match.id).where(
                        or_(Match.home_team_id == team.id, Match.away_team_id == team.id)
                    )
                )
            ).scalars().all()
            if team_match_ids:
                ev_rows = (
                    await db.execute(
                        select(MatchEventRow).where(
                            MatchEventRow.match_id.in_(team_match_ids),
                            MatchEventRow.team_abbr == old_abbr,
                        )
                    )
                ).scalars().all()
                for ev in ev_rows:
                    ev.team_abbr = cleaned_abbr

    if payload.full_name is not None:
        cleaned_name = payload.full_name.strip()
        if len(cleaned_name) < 2 or len(cleaned_name) > 120:
            raise HTTPException(
                status_code=422,
                detail="El nombre completo del equipo debe tener entre 2 y 120 caracteres.",
            )
        team.full_name = cleaned_name

    fields_set = payload.model_fields_set
    if "manager_name" in fields_set:
        clean_mgr = (payload.manager_name or "").strip()
        team.manager_name = clean_mgr[:120] if clean_mgr else None

    if "stadium_name" in fields_set:
        clean_stad = (payload.stadium_name or "").strip()
        team.stadium_name = clean_stad[:120] if clean_stad else None

    if "crest_url" in fields_set:
        clean_crest = (payload.crest_url or "").strip()
        if clean_crest and not (
            clean_crest.startswith("https://") or clean_crest.startswith("http://")
        ):
            raise HTTPException(
                status_code=422,
                detail="La URL del escudo debe comenzar por http:// o https://.",
            )
        team.crest_url = clean_crest or None
        lg_row = (
            await db.execute(select(League).where(League.id == team.league_id))
        ).scalar_one_or_none()
        if lg_row is not None:
            rules = dict(lg_row.rules_json) if isinstance(lg_row.rules_json, dict) else {}
            tc = dict(rules.get("team_crests", {})) if isinstance(rules.get("team_crests"), dict) else {}
            if team.crest_url:
                tc[team.id] = team.crest_url
            else:
                tc.pop(team.id, None)
            rules["team_crests"] = tc
            lg_row.rules_json = rules

    await db.commit()
    await db.refresh(team)
    crest_map = await resolve_team_crests(db, [team.id])
    return {
        "team_id": team.id,
        "league_id": team.league_id,
        "old_abbr": old_abbr,
        "abbr": team.abbr,
        "full_name": team.full_name,
        "crest_url": crest_map.get(team.id),
        "manager_name": team.manager_name,
        "stadium_name": team.stadium_name,
    }


@router.delete("/teams/{team_id}")
async def delete_team(
    team_id: str,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delete a team and its standings, matches, players, and lineups."""
    team = (await db.execute(select(Team).where(Team.id == team_id))).scalar_one_or_none()
    if team is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado.")

    matches = (
        await db.execute(
            select(Match).where(
                or_(Match.home_team_id == team_id, Match.away_team_id == team_id)
            )
        )
    ).scalars().all()
    if any(m.status in ("QUEUED", "SIMULATING") for m in matches):
        raise HTTPException(
            status_code=409,
            detail="No se puede eliminar el equipo mientras tiene partidos en cola o simulándose.",
        )
    match_ids = [m.id for m in matches]
    if match_ids:
        await db.execute(delete(MatchEventRow).where(MatchEventRow.match_id.in_(match_ids)))
        await db.execute(
            delete(MatchPlayerStatRow).where(MatchPlayerStatRow.match_id.in_(match_ids))
        )
        await db.execute(
            delete(Lineup).where(Lineup.match_id.in_(match_ids))
        )
        await db.execute(delete(Match).where(Match.id.in_(match_ids)))

    await db.execute(delete(Standing).where(Standing.team_id == team_id))
    await db.execute(delete(Lineup).where(Lineup.team_id == team_id))
    await db.execute(delete(MatchPlayerStatRow).where(MatchPlayerStatRow.team_id == team_id))
    await db.execute(delete(Player).where(Player.team_id == team_id))

    # Also clean up all team references in every league/cup rules_json
    all_leagues = (await db.execute(select(League))).scalars().all()
    for lg in all_leagues:
        cleaned_rules, changed = remove_team_refs_from_rules(lg.rules_json, {team_id})
        if changed and cleaned_rules is not None:
            lg.rules_json = cleaned_rules

    abbr = team.abbr
    full_name = team.full_name
    await db.delete(team)
    await db.commit()
    return {"deleted_team_id": team_id, "abbr": abbr, "full_name": full_name}


@router.post(
    "/admin/leagues/transfermarkt-preview",
    response_model=TransfermarktCompetitionPreviewResponse,
)
async def preview_competition_from_transfermarkt(
    payload: TransfermarktPreviewRequest,
    _admin: User = Depends(require_admin),
) -> TransfermarktCompetitionPreviewResponse:
    """Fetch a Transfermarkt division/competition page and return its selectable club list."""
    try:
        preview = await fetch_transfermarkt_competition_preview(payload.url)
    except TransfermarktError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return TransfermarktCompetitionPreviewResponse(
        competition_id=preview.competition_id,
        competition_name=preview.competition_name,
        suggested_slug=preview.suggested_slug,
        season_label=preview.season_label,
        source_url=preview.source_url,
        crest_url=preview.crest_url,
        warnings=preview.warnings,
        clubs=[
            TransfermarktDivisionClubPublic(
                club_id=c.club_id,
                club_name=c.club_name,
                suggested_abbr=c.suggested_abbr,
                club_url=c.club_url,
                crest_url=c.crest_url,
                squad_size=c.squad_size,
                avg_age=c.avg_age,
                market_value_eur=c.market_value_eur,
                market_value_display=c.market_value_display,
            )
            for c in preview.clubs
        ],
    )


@router.get("/admin/transfermarkt/club-search", response_model=TransfermarktClubSearchResponse)
async def search_transfermarkt_club_crests(
    query: str = Query(min_length=2, max_length=120),
    _admin: User = Depends(require_admin),
) -> TransfermarktClubSearchResponse:
    """Search Transfermarkt for matching clubs and their official crest URLs."""
    try:
        matches = await search_transfermarkt_clubs(query)
    except TransfermarktError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return TransfermarktClubSearchResponse(
        query=query.strip(),
        results=[
            TransfermarktClubSearchItemPublic(
                club_id=m.club_id,
                club_name=m.club_name,
                club_url=m.club_url,
                crest_url=m.crest_url,
                country=m.country,
            )
            for m in matches
        ],
    )


@router.post("/admin/teams/transfermarkt-preview", response_model=TransfermarktPreviewResponse)
async def preview_team_from_transfermarkt(
    payload: TransfermarktPreviewRequest,
    _admin: User = Depends(require_admin),
) -> TransfermarktPreviewResponse:
    """Fetch a Transfermarkt club squad and synthesize ESMS 5-9 attributes for admin preview."""
    try:
        preview = await fetch_transfermarkt_squad_preview(payload.url)
    except TransfermarktError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return TransfermarktPreviewResponse(
        club_id=preview.club_id,
        club_name=preview.club_name,
        suggested_abbr=preview.suggested_abbr,
        source_url=preview.source_url,
        crest_url=preview.crest_url,
        stadium_name=preview.stadium_name,
        warnings=preview.warnings,
        players=[
            TransfermarktPlayerPreviewPublic(
                name=p.name,
                display_name=p.display_name,
                age=p.age,
                nat=p.nat,
                nationality_name=p.nationality_name,
                position_tm=p.position_tm,
                position_esms=p.position_esms,  # type: ignore[arg-type]
                st=p.st,
                tk=p.tk,
                ps=p.ps,
                sh=p.sh,
                sm=p.sm,
                vel=p.vel,
                ag=p.ag,
                market_value_eur=p.market_value_eur,
                market_value_display=p.market_value_display,
                appearances=p.appearances,
                minutes_played=p.minutes_played,
                goals=p.goals,
                assists=p.assists,
                yellow_cards=p.yellow_cards,
                red_cards=p.red_cards,
                height_cm=p.height_cm,
                foot=p.foot,
                quality_score=p.quality_score,
            )
            for p in preview.players
        ],
    )


async def persist_transfermarkt_team(
    db: AsyncSession,
    *,
    league: League,
    abbr: str,
    full_name: str,
    source_url: str | None,
    crest_url: str | None,
    players: Sequence[Any],
    manager_user_id: str | None = None,
    manager_name: str | None = None,
    stadium_name: str | None = None,
    attach_to_standings: bool = True,
) -> tuple[Team, str | None]:
    """Persist a Transfermarkt club, its squad players, crest/stadium metadata, and standing row."""
    clean_abbr = abbr.strip().upper()
    resolved_crest = crest_url or build_transfermarkt_crest_url(source_url=source_url)
    clean_mgr = (manager_name or "").strip()[:120] or None
    clean_stad = (stadium_name or "").strip()[:120] or None
    team = Team(
        league_id=league.id,
        abbr=clean_abbr,
        full_name=full_name.strip(),
        crest_url=resolved_crest,
        manager_name=clean_mgr,
        stadium_name=clean_stad,
        manager_user_id=manager_user_id,
    )
    db.add(team)
    await db.flush()
    if attach_to_standings:
        await _attach_team_to_standings(db, league.id, team.id)

    if resolved_crest:
        rules = dict(league.rules_json) if isinstance(league.rules_json, dict) else {}
        tc = dict(rules.get("team_crests", {})) if isinstance(rules.get("team_crests"), dict) else {}
        tc[team.id] = resolved_crest
        rules["team_crests"] = tc
        league.rules_json = rules

    used_names: set[str] = set()
    for p in players:
        safe_name = format_esms_player_name(p.name, used_names)[:64]
        db.add(
            Player(
                team_id=team.id,
                name=safe_name,
                age=p.age,
                nat=p.nat.strip().lower()[:3] or "esp",
                st=p.st,
                tk=p.tk,
                ps=p.ps,
                sh=p.sh,
                sm=p.sm,
                vel=p.vel,
                ag=p.ag,
                legacy_meta_json={
                    "source": "transfermarkt",
                    "source_url": source_url,
                    "crest_url": resolved_crest,
                    "position_esms": p.position_esms,
                    "market_value_eur": p.market_value_eur,
                },
            )
        )
    return team, resolved_crest


async def import_transfermarkt_clubs_into_league(
    db: AsyncSession,
    *,
    league: League,
    clubs: Sequence[Any],
    existing_abbrs: set[str] | None = None,
    attach_to_standings: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Validate selected Transfermarkt clubs, fetch their squads concurrently, and persist them."""
    seen_abbrs: set[str] = set()
    existing = existing_abbrs or set()
    for club_sel in clubs:
        abbr = club_sel.abbr.strip().upper()
        if abbr in seen_abbrs:
            raise HTTPException(
                status_code=409,
                detail=f"Abreviatura duplicada en la selección: '{abbr}'. Cambia las abreviaturas repetidas antes de importar.",
            )
        if abbr in existing:
            raise HTTPException(
                status_code=409,
                detail=f"El equipo '{abbr}' ya existe en esta liga.",
            )
        seen_abbrs.add(abbr)
        try:
            parse_transfermarkt_club_url(club_sel.url)
        except TransfermarktError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    results = await fetch_transfermarkt_squads_batch(
        [c.url for c in clubs],
        max_concurrency=5,
    )

    created_teams: list[dict[str, Any]] = []
    failed_clubs: list[dict[str, str]] = []
    for club_sel, res in zip(clubs, results, strict=True):
        abbr = club_sel.abbr.strip().upper()
        if isinstance(res, Exception):
            failed_clubs.append(
                {
                    "abbr": abbr,
                    "club_name": club_sel.full_name.strip(),
                    "error": str(res),
                }
            )
            continue
        assert isinstance(res, TransfermarktSquadPreview)
        team, resolved_crest = await persist_transfermarkt_team(
            db,
            league=league,
            abbr=abbr,
            full_name=club_sel.full_name.strip() or res.club_name,
            source_url=res.source_url,
            crest_url=club_sel.crest_url or res.crest_url,
            players=res.players,
            stadium_name=club_sel.stadium_name or res.stadium_name,
            attach_to_standings=attach_to_standings,
        )
        created_teams.append(
            {
                "team_id": team.id,
                "league_id": league.id,
                "abbr": team.abbr,
                "full_name": team.full_name,
                "crest_url": resolved_crest,
                "manager_name": team.manager_name,
                "stadium_name": team.stadium_name,
                "players_created": len(res.players),
            }
        )

    if not created_teams:
        first_err = failed_clubs[0]["error"] if failed_clubs else "Error desconocido."
        raise HTTPException(
            status_code=502,
            detail=f"No se pudo importar ningún club desde Transfermarkt: {first_err}",
        )

    return created_teams, failed_clubs


@router.post("/leagues/{league_id}/teams/from-transfermarkt", status_code=status.HTTP_201_CREATED)
async def create_team_from_transfermarkt(
    league_id: str,
    payload: TeamFromTransfermarktRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Create a club and its synthesized squad in a league atomically."""
    league = (await db.execute(select(League).where(League.id == league_id))).scalar_one_or_none()
    if league is None:
        raise HTTPException(status_code=404, detail="Liga no encontrada.")

    abbr = payload.abbr.strip().upper()
    dup = (
        await db.execute(
            select(Team).where(Team.league_id == league_id, func.upper(Team.abbr) == abbr)
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(status_code=409, detail=f"El equipo '{abbr}' ya existe en esta liga.")

    validated_mgr_uid = await _validate_manager_user_id(db, payload.manager_user_id)
    team, resolved_crest = await persist_transfermarkt_team(
        db,
        league=league,
        abbr=abbr,
        full_name=payload.full_name,
        source_url=payload.source_url,
        crest_url=payload.crest_url,
        players=payload.players,
        manager_user_id=validated_mgr_uid,
        manager_name=payload.manager_name,
        stadium_name=payload.stadium_name,
        attach_to_standings=True,
    )

    await db.commit()
    await db.refresh(team)
    return {
        "team_id": team.id,
        "league_id": team.league_id,
        "abbr": team.abbr,
        "full_name": team.full_name,
        "crest_url": resolved_crest,
        "manager_name": team.manager_name,
        "stadium_name": team.stadium_name,
        "players_created": len(payload.players),
    }


@router.post("/leagues/{league_id}/teams/bulk-from-transfermarkt", status_code=status.HTTP_201_CREATED)
async def bulk_create_teams_from_transfermarkt(
    league_id: str,
    payload: BulkTeamsFromTransfermarktRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Fetch and import multiple selected Transfermarkt clubs into an existing league."""
    league = (await db.execute(select(League).where(League.id == league_id))).scalar_one_or_none()
    if league is None:
        raise HTTPException(status_code=404, detail="Liga no encontrada.")

    existing_rows = (
        await db.execute(select(Team.abbr).where(Team.league_id == league_id))
    ).scalars().all()
    created_teams, failed_clubs = await import_transfermarkt_clubs_into_league(
        db,
        league=league,
        clubs=payload.clubs,
        existing_abbrs={str(a).upper() for a in existing_rows},
        attach_to_standings=True,
    )
    await db.commit()
    return {
        "league_id": league.id,
        "teams_created": len(created_teams),
        "teams": created_teams,
        "failed_clubs": failed_clubs,
    }


@router.post("/leagues/{league_id}/teams", status_code=status.HTTP_201_CREATED)
async def create_team(
    league_id: str,
    payload: TeamCreateRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    league = (await db.execute(select(League).where(League.id == league_id))).scalar_one_or_none()
    if league is None:
        raise HTTPException(status_code=404, detail="Liga no encontrada.")
    abbr = payload.abbr.upper()
    dup = (
        await db.execute(
            select(Team).where(Team.league_id == league_id, func.upper(Team.abbr) == abbr)
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(status_code=409, detail=f"El equipo '{abbr}' ya existe en esta liga.")

    validated_mgr_uid = await _validate_manager_user_id(db, payload.manager_user_id)
    clean_mgr = (payload.manager_name or "").strip()[:120] or None
    clean_stad = (payload.stadium_name or "").strip()[:120] or None
    team = Team(
        league_id=league_id,
        abbr=abbr,
        full_name=payload.full_name,
        crest_url=(payload.crest_url or "").strip() or None,
        manager_name=clean_mgr,
        stadium_name=clean_stad,
        manager_user_id=validated_mgr_uid,
    )
    db.add(team)
    await db.flush()
    if team.crest_url:
        rules = dict(league.rules_json) if isinstance(league.rules_json, dict) else {}
        tc = dict(rules.get("team_crests", {})) if isinstance(rules.get("team_crests"), dict) else {}
        tc[team.id] = team.crest_url
        rules["team_crests"] = tc
        league.rules_json = rules
    await _attach_team_to_standings(db, league_id, team.id)
    await db.commit()
    await db.refresh(team)
    return {
        "id": team.id,
        "league_id": team.league_id,
        "abbr": team.abbr,
        "full_name": team.full_name,
        "crest_url": team.crest_url,
        "manager_name": team.manager_name,
        "stadium_name": team.stadium_name,
        "manager_user_id": team.manager_user_id,
    }


def _resolve_and_sort_roster(players: list[Player]) -> list[tuple[Player, str]]:
    """Resolve 12-position ESMS codes and sort players in tactical position + ascending skill/exp order."""
    with_pos: list[tuple[Player, str]] = []
    for p in players:
        meta = p.legacy_meta_json if isinstance(p.legacy_meta_json, dict) else None
        pos = infer_player_position_esms(
            name=p.name,
            st=p.st,
            tk=p.tk,
            ps=p.ps,
            sh=p.sh,
            meta=meta,
        )
        with_pos.append((p, pos))

    with_pos.sort(
        key=lambda item: build_roster_sort_key(
            position_esms=item[1],
            st=item[0].st,
            tk=item[0].tk,
            ps=item[0].ps,
            sh=item[0].sh,
            st_ab=item[0].st_ab,
            tk_ab=item[0].tk_ab,
            ps_ab=item[0].ps_ab,
            sh_ab=item[0].sh_ab,
            name=item[0].name,
        )
    )
    return with_pos


def render_team_roster_txt(
    raw_players: list[Player], *, use_legacy_27: bool
) -> str:
    """Resolve ESMS positions, sort players canonically, and render a .txt roster file."""
    sorted_players = _resolve_and_sort_roster(raw_players)
    return export_roster_txt(
        [orm_player_to_engine(p) for p, _pos in sorted_players],
        format_mode="LEGACY_27" if use_legacy_27 else "MODERN_31",
    )


@router.get("/teams/{team_id}")
async def get_team_roster(team_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    team = (await db.execute(select(Team).where(Team.id == team_id))).scalar_one_or_none()
    if team is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado.")

    crest_map = await resolve_team_crests(db, [team.id])
    raw_players = (
        await db.execute(select(Player).where(Player.team_id == team_id))
    ).scalars().all()
    sorted_players = _resolve_and_sort_roster(list(raw_players))
    return {
        "team": {
            "id": team.id,
            "league_id": team.league_id,
            "abbr": team.abbr,
            "full_name": team.full_name,
            "crest_url": crest_map.get(team.id),
            "manager_name": team.manager_name,
            "stadium_name": team.stadium_name,
            "manager_user_id": team.manager_user_id,
        },
        "players": [
            PlayerPublic(
                id=p.id,
                team_id=p.team_id,
                name=p.name,
                age=p.age,
                nat=p.nat,
                position_esms=pos,
                st=p.st,
                tk=p.tk,
                ps=p.ps,
                sh=p.sh,
                sm=p.sm,
                vel=p.vel,
                ag=p.ag,
                st_ab=p.st_ab,
                tk_ab=p.tk_ab,
                ps_ab=p.ps_ab,
                sh_ab=p.sh_ab,
                gam=p.gam,
                sub=p.sub,
                min_played=p.min_played,
                mom=p.mom,
                rat_avg=p.rat_avg,
                sav=p.sav,
                con=p.con,
                ktk=p.ktk,
                kps=p.kps,
                sht=p.sht,
                sot=p.sot,
                gls=p.gls,
                ass=p.ass,
                dp=p.dp,
                inj=p.inj,
                sus=p.sus,
                fit=p.fit,
            )
            for p, pos in sorted_players
        ],
    }


@router.get("/teams/{team_id}/export-txt")
async def export_team_txt(
    team_id: str,
    fmt: Literal["auto", "modern", "legacy"] = Query(default="auto"),
    league_id: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> Response:
    team = (await db.execute(select(Team).where(Team.id == team_id))).scalar_one_or_none()
    if team is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado.")

    target_league_id = league_id or team.league_id
    engine_mode = "MODERN"
    if target_league_id:
        lg = (
            await db.execute(select(League).where(League.id == target_league_id))
        ).scalar_one_or_none()
        if lg is not None and isinstance(lg.rules_json, dict):
            engine_mode = str(lg.rules_json.get("engine_mode", "MODERN")).upper()

    use_legacy_27 = fmt == "legacy" or (fmt == "auto" and engine_mode == "LEGACY")
    raw_players = (
        await db.execute(select(Player).where(Player.team_id == team_id))
    ).scalars().all()
    txt = render_team_roster_txt(list(raw_players), use_legacy_27=use_legacy_27)
    filename = f"{team.abbr.lower()}.txt"
    return Response(
        content=txt,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
