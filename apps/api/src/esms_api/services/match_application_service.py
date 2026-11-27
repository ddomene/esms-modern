"""Idempotent ACID match execution and league projection application service."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from dataclasses import asdict, fields
from datetime import UTC, datetime
from typing import Any

from esms_api.auth.security import get_validated_secret_key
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
)
from esms_api.services.transfermarkt_service import infer_player_position_esms
from esms_engine import (
    RERATER_ROLE_KEYS,
    AbConfig,
    CompetitionRules,
    EngineMode,
    FormationPolicy,
    LineupSlot,
    MatchInput,
    MatchResult,
    PlayerInput,
    Position,
    ReraterBracket,
    ReraterConfig,
    ReraterFrequency,
    TacticsMatrix,
    TeamInput,
    apply_engine_mode_to_tactics,
    apply_player_match_progression,
    default_rerater_brackets,
    default_tactics_matrix,
    default_tactics_matrix_for_mode,
    legacy_fifa_formation_policy,
    simulate_match,
)
from esms_engine.narrator import pick_referee_name
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

GENESIS_SEAL = "GENESIS-0000-0000-0000"


class MatchApplicationError(ValueError):
    """Raised when a match lacks valid prerequisites to be simulated or applied."""


def compute_lineup_commitment_hash(home_input: TeamInput, away_input: TeamInput) -> str:
    """Compute a deterministic SHA-256 fingerprint (24 hex chars) of both teams' pre-match lineups."""
    payload = {
        "home": {
            "team_id": home_input.team_id,
            "tactic": home_input.tactic,
            "aggression": int(home_input.aggression),
            "starters": [(s.player_id, s.position.value) for s in home_input.starters],
            "bench": [(b.player_id, b.position.value) for b in home_input.bench],
            "pk_taker_id": home_input.pk_taker_id,
            "orders": list(home_input.orders),
        },
        "away": {
            "team_id": away_input.team_id,
            "tactic": away_input.tactic,
            "aggression": int(away_input.aggression),
            "starters": [(s.player_id, s.position.value) for s in away_input.starters],
            "bench": [(b.player_id, b.position.value) for b in away_input.bench],
            "pk_taker_id": away_input.pk_taker_id,
            "orders": list(away_input.orders),
        },
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()[:24]


def compute_roster_pre_match_hash(home_players: list[Player], away_players: list[Player]) -> str:
    """Compute a deterministic SHA-256 fingerprint (24 hex chars) of pre-match player attributes."""
    all_rows = sorted(
        [*home_players, *away_players],
        key=lambda p: str(p.id),
    )
    snapshot = [
        (
            str(p.id),
            int(p.st),
            int(p.tk),
            int(p.ps),
            int(p.sh),
            int(p.sm),
            int(p.vel),
            int(p.ag),
            int(p.fit),
            int(p.inj),
            int(p.sus),
            int(p.dp),
        )
        for p in all_rows
    ]
    raw = json.dumps(snapshot, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()[:24]


def derive_canonical_match_seed(
    competition_id: str,
    match_id: str,
    round_number: int,
    home_team_id: str,
    away_team_id: str,
    lineup_hash: str,
    roster_hash: str,
) -> int:
    """Derive an unmanipulable deterministic 31-bit seed via HMAC-SHA256.

    Because this seed is deterministically bound to the fixture identity, pre-match rosters,
    and submitted lineups, re-running or save-scumming the simulation always produces the
    exact same match outcome.
    """
    secret = get_validated_secret_key().encode()
    msg = (
        f"ESMS-CANONICAL-SEED|{competition_id}|{match_id}|R{round_number}|"
        f"{home_team_id}|{away_team_id}|{lineup_hash}|{roster_hash}"
    ).encode()
    digest = hmac.new(secret, msg, hashlib.sha256).digest()
    val = int.from_bytes(digest[:8], "big") % 2_147_483_646
    return max(1, val)


def compute_events_digest(
    events: list[Any],
    home_score: int,
    away_score: int,
    pen_home: int | None,
    pen_away: int | None,
) -> str:
    """Compute a deterministic SHA-256 digest (24 hex chars) over the match score and event timeline."""
    ev_tuples: list[tuple[Any, ...]] = []
    for ev in events:
        ev_type = ev.event_type.value if hasattr(ev.event_type, "value") else str(ev.event_type)
        ev_tuples.append(
            (
                int(ev.seq),
                int(ev.minute),
                int(ev.added_minute),
                ev_type,
                str(ev.team_abbr or ""),
                str(ev.primary_player_id or ""),
                str(ev.secondary_player_id or ""),
            )
        )
    payload = {
        "score": [int(home_score), int(away_score), pen_home, pen_away],
        "events": ev_tuples,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()[:24]


def compute_integrity_seal(
    *,
    match_id: str,
    competition_id: str,
    round_number: int,
    home_score: int,
    away_score: int,
    seed: int,
    seed_mode: str,
    simulation_seq: int,
    prev_seal: str,
    lineup_hash: str,
    roster_hash: str,
    events_digest: str,
) -> str:
    """Compute an official HMAC-SHA256 seal formatted as ESMS-SEAL-XXXX-XXXX-XXXX-XXXX."""
    secret = get_validated_secret_key().encode()
    msg = (
        f"ESMS-SEAL-V1|{match_id}|{competition_id}|R{round_number}|"
        f"{home_score}-{away_score}|SEED:{seed}|{seed_mode}|"
        f"SEQ:{simulation_seq}|PREV:{prev_seal}|"
        f"L:{lineup_hash}|R:{roster_hash}|E:{events_digest}"
    ).encode()
    hex_sig = hmac.new(secret, msg, hashlib.sha256).hexdigest()[:16].upper()
    return f"ESMS-SEAL-{hex_sig[0:4]}-{hex_sig[4:8]}-{hex_sig[8:12]}-{hex_sig[12:16]}"


def orm_player_to_engine(player: Player) -> PlayerInput:
    """Convert ORM Player row to immutable engine PlayerInput."""
    return PlayerInput(
        player_id=player.id,
        name=player.name,
        age=player.age,
        nat=player.nat,
        st=player.st,
        tk=player.tk,
        ps=player.ps,
        sh=player.sh,
        sm=player.sm,
        vel=player.vel,
        ag=player.ag,
        st_ab=player.st_ab,
        tk_ab=player.tk_ab,
        ps_ab=player.ps_ab,
        sh_ab=player.sh_ab,
        gam=player.gam,
        sub=player.sub,
        min_played=player.min_played,
        mom=player.mom,
        rat_avg=player.rat_avg,
        sav=player.sav,
        con=player.con,
        ktk=player.ktk,
        kps=player.kps,
        sht=player.sht,
        sot=player.sot,
        gls=player.gls,
        ass=player.ass,
        dp=player.dp,
        inj=player.inj,
        sus=player.sus,
        fit=player.fit,
    )


def rules_from_json(
    rules_json: dict[str, Any], extra_time: bool = False, penalties: bool = False
) -> CompetitionRules:
    """Hydrate CompetitionRules dataclass from JSON persisted on League."""
    rjson = rules_json if isinstance(rules_json, dict) else {}
    raw_mode = str(rjson.get("engine_mode") or "MODERN").upper()
    engine_mode: EngineMode = "LEGACY" if raw_mode == "LEGACY" else "MODERN"

    raw_ab = rjson.get("ab_config")
    ab_dict = raw_ab if isinstance(raw_ab, dict) else {}
    raw_fp = rjson.get("formation_policy")
    fp_dict = raw_fp if isinstance(raw_fp, dict) else {}
    raw_max_per_pos = fp_dict.get("max_per_position")
    max_per_pos = (
        {Position(k): int(v) for k, v in raw_max_per_pos.items()}
        if isinstance(raw_max_per_pos, dict)
        else {}
    )
    default_fp = (
        legacy_fifa_formation_policy() if engine_mode == "LEGACY" else FormationPolicy()
    )
    allowed_raw = fp_dict.get("allowed_positions")
    allowed_positions = (
        tuple(Position(str(p).upper()) for p in allowed_raw)
        if isinstance(allowed_raw, list) and allowed_raw
        else default_fp.allowed_positions
    )

    def _fp_val(key: str, default: Any) -> Any:
        val = fp_dict.get(key)
        return default if val is None else val

    raw_min_bench = int(_fp_val("min_bench", default_fp.min_bench))
    fallback_max_bench = (
        rjson.get("max_bench")
        if rjson.get("max_bench") is not None
        else default_fp.max_bench
    )
    raw_max_bench = int(_fp_val("max_bench", fallback_max_bench))
    eff_min_bench = max(5, min(12, raw_min_bench))
    eff_max_bench = max(eff_min_bench, min(12, raw_max_bench))

    fp = FormationPolicy(
        enforce_line_limits=bool(_fp_val("enforce_line_limits", default_fp.enforce_line_limits)),
        exact_gk=int(_fp_val("exact_gk", default_fp.exact_gk)),
        max_per_position=max_per_pos or default_fp.max_per_position,
        min_defenders=int(_fp_val("min_defenders", default_fp.min_defenders)),
        max_defenders=int(_fp_val("max_defenders", default_fp.max_defenders)),
        min_midfielders=int(_fp_val("min_midfielders", default_fp.min_midfielders)),
        max_midfielders=int(_fp_val("max_midfielders", default_fp.max_midfielders)),
        min_forwards=int(_fp_val("min_forwards", default_fp.min_forwards)),
        max_forwards=int(_fp_val("max_forwards", default_fp.max_forwards)),
        min_bench=eff_min_bench,
        max_bench=eff_max_bench,
        allow_injured_or_suspended=bool(
            _fp_val("allow_injured_or_suspended", default_fp.allow_injured_or_suspended)
        ),
        min_fit=int(_fp_val("min_fit", default_fp.min_fit)),
        allowed_positions=allowed_positions,
    )
    raw_sat = rjson.get("saturation_penalties")
    if isinstance(raw_sat, (list, tuple)) and len(raw_sat) > 0:
        sat_penalties = tuple(float(x) for x in raw_sat)
    else:
        sat_penalties = (0.75, 0.55, 0.40)

    _ab_field_names = {f.name for f in fields(AbConfig)}
    ab_cfg = AbConfig(**{k: v for k, v in ab_dict.items() if k in _ab_field_names})

    rer_dict = rjson.get("rerater_config")
    if isinstance(rer_dict, dict):
        raw_freq = rer_dict.get("frequency")
        freq: ReraterFrequency | None = (
            raw_freq
            if raw_freq in ("PER_ROUND", "WEEKLY", "MONTHLY", "PER_SEASON")
            else None
        )
        raw_brackets = rer_dict.get("brackets")
        if isinstance(raw_brackets, list) and len(raw_brackets) > 0:
            parsed_brackets = tuple(
                ReraterBracket(
                    label=str(b.get("label") or f"{b.get('min_age', 14)}–{b.get('max_age') or '+'}"),
                    min_age=int(b.get("min_age", 14)),
                    max_age=(int(b["max_age"]) if b.get("max_age") is not None else None),
                    deltas={
                        k: int((b.get("deltas") or {}).get(k, 0))
                        for k in RERATER_ROLE_KEYS
                    },
                )
                for b in raw_brackets
                if isinstance(b, dict)
            )
            rerater_cfg = ReraterConfig(
                frequency=freq,
                brackets=parsed_brackets or default_rerater_brackets(freq),
            )
        else:
            rerater_cfg = ReraterConfig(
                frequency=freq,
                brackets=default_rerater_brackets(freq),
            )
    else:
        rerater_cfg = ReraterConfig()

    return CompetitionRules(
        home_bonus=float(rjson.get("home_bonus", 200.0)),
        dp_for_yellow=int(rjson.get("dp_for_yellow", 2)),
        dp_for_red=int(rjson.get("dp_for_red", 10)),
        suspension_margin=int(rjson.get("suspension_margin", 10)),
        direct_red_extra_ban=int(rjson.get("direct_red_extra_ban", 0)),
        dp_mode=rjson.get("dp_mode", "reset"),
        max_injury_length=int(rjson.get("max_injury_length", 9)),
        updtr_fitness_gain=int(rjson.get("updtr_fitness_gain", 20)),
        updtr_fitness_after_injury=int(rjson.get("updtr_fitness_after_injury", 80)),
        max_subs_regular=int(rjson.get("max_subs_regular", 5)),
        max_sub_windows_regular=int(rjson.get("max_sub_windows_regular", 3)),
        extra_time_extra_sub=int(rjson.get("extra_time_extra_sub", 1)),
        extra_time_extra_window=int(rjson.get("extra_time_extra_window", 1)),
        var_enabled=bool(rjson.get("var_enabled", True)),
        var_goal_cancel_prob=float(rjson.get("var_goal_cancel_prob", 0.055)),
        var_penalty_overturn_prob=float(rjson.get("var_penalty_overturn_prob", 0.08)),
        var_red_upgrade_prob=float(rjson.get("var_red_upgrade_prob", 0.04)),
        var_penalty_confirm_prob=float(rjson.get("var_penalty_confirm_prob", 0.12)),
        vel_ref=float(rjson.get("vel_ref", 12.0)),
        gk_fatigue_scale=float(rjson.get("gk_fatigue_scale", 0.25)),
        saturation_penalties=sat_penalties,
        extra_time_enabled=extra_time,
        penalties_enabled=penalties,
        language=str(rjson.get("language", "es")),
        ab_config=ab_cfg,
        rerater_config=rerater_cfg,
        formation_policy=fp,
        engine_mode=engine_mode,
    )


def rules_to_settings_dict(rules: CompetitionRules) -> dict[str, Any]:
    """Serialize CompetitionRules dataclass into a flat+nested dict suitable for API & rules_json."""
    fp = rules.formation_policy
    allowed = (
        [p.value for p in fp.allowed_positions]
        if fp.allowed_positions is not None
        else [p.value for p in Position]
    )
    return {
        "engine_mode": rules.engine_mode,
        "home_bonus": rules.home_bonus,
        "language": rules.language,
        "max_bench": fp.max_bench,
        "max_subs_regular": rules.max_subs_regular,
        "max_sub_windows_regular": rules.max_sub_windows_regular,
        "extra_time_extra_sub": rules.extra_time_extra_sub,
        "extra_time_extra_window": rules.extra_time_extra_window,
        "var_enabled": rules.var_enabled,
        "var_goal_cancel_prob": rules.var_goal_cancel_prob,
        "var_penalty_overturn_prob": rules.var_penalty_overturn_prob,
        "var_red_upgrade_prob": rules.var_red_upgrade_prob,
        "var_penalty_confirm_prob": rules.var_penalty_confirm_prob,
        "dp_for_yellow": rules.dp_for_yellow,
        "dp_for_red": rules.dp_for_red,
        "suspension_margin": rules.suspension_margin,
        "direct_red_extra_ban": rules.direct_red_extra_ban,
        "dp_mode": rules.dp_mode,
        "max_injury_length": rules.max_injury_length,
        "updtr_fitness_gain": rules.updtr_fitness_gain,
        "updtr_fitness_after_injury": rules.updtr_fitness_after_injury,
        "vel_ref": rules.vel_ref,
        "gk_fatigue_scale": rules.gk_fatigue_scale,
        "saturation_penalties": list(rules.saturation_penalties),
        "ab_config": asdict(rules.ab_config),
        "rerater_config": {
            "frequency": rules.rerater_config.frequency,
            "brackets": [
                {
                    "label": b.label,
                    "min_age": int(b.min_age),
                    "max_age": int(b.max_age) if b.max_age is not None else None,
                    "deltas": {k: int(b.deltas.get(k, 0)) for k in RERATER_ROLE_KEYS},
                }
                for b in rules.rerater_config.brackets
            ],
        },
        "formation_policy": {
            "enforce_line_limits": fp.enforce_line_limits,
            "exact_gk": fp.exact_gk,
            "min_defenders": fp.min_defenders,
            "max_defenders": fp.max_defenders,
            "min_midfielders": fp.min_midfielders,
            "max_midfielders": fp.max_midfielders,
            "min_forwards": fp.min_forwards,
            "max_forwards": fp.max_forwards,
            "min_bench": fp.min_bench,
            "max_bench": fp.max_bench,
            "allow_injured_or_suspended": fp.allow_injured_or_suspended,
            "min_fit": fp.min_fit,
            "allowed_positions": allowed,
            "max_per_position": {pos.value: int(cnt) for pos, cnt in fp.max_per_position.items()},
        },
    }


def serialize_tactics_matrix(matrix: TacticsMatrix) -> dict[str, Any]:
    """Serialize TacticsMatrix cleanly for JSON persistence."""
    bonuses_list = [
        {
            "own_tactic": own_t,
            "opp_tactic": opp_t,
            "position": pos.value,
            "skill": sk,
            "bonus": float(val),
        }
        for (own_t, opp_t), pos_sk_map in sorted(matrix.bonuses.items())
        for (pos, sk), val in sorted(pos_sk_map.items(), key=lambda kv: (kv[0][0].value, kv[0][1]))
    ]
    return {
        "tactic_names": dict(matrix.tactic_names),
        "multipliers": {
            tact: {pos.value: dict(skills) for pos, skills in pos_map.items()}
            for tact, pos_map in matrix.multipliers.items()
        },
        "vel_weights": {pos.value: float(w) for pos, w in matrix.vel_weights.items()},
        "natural_quotas": {pos.value: int(q) for pos, q in matrix.natural_quotas.items()},
        "bonuses": bonuses_list,
    }


def deserialize_tactics_matrix(
    payload: dict[str, Any], engine_mode: str = "MODERN"
) -> TacticsMatrix:
    """Hydrate TacticsMatrix from persisted JSON."""
    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("multipliers"), dict)
        or not payload["multipliers"]
    ):
        return default_tactics_matrix_for_mode(engine_mode)
    base = default_tactics_matrix()
    raw_names = payload.get("tactic_names")
    loaded_names = dict(raw_names) if isinstance(raw_names, dict) and raw_names else dict(base.tactic_names)
    mults: dict[str, dict[Position, dict[str, float]]] = {}
    for tact, pos_map in payload["multipliers"].items():
        if not isinstance(pos_map, dict):
            continue
        mults[tact] = {
            Position(p): {sk: float(v) for sk, v in sk_map.items()}
            for p, sk_map in pos_map.items()
            if isinstance(sk_map, dict)
        }
    if not mults:
        return default_tactics_matrix_for_mode(engine_mode)
    # Ensure penalized 442T tactic ("T") is always present even on older persisted TacticSet rows
    for code, name in base.tactic_names.items():
        if code not in loaded_names and code == "T":
            loaded_names[code] = name
        if code not in mults and code == "T":
            mults[code] = base.multipliers[code]
    base.tactic_names = loaded_names
    base.multipliers = mults
    if "vel_weights" in payload and isinstance(payload["vel_weights"], dict) and payload["vel_weights"]:
        base.vel_weights = {Position(p): float(v) for p, v in payload["vel_weights"].items()}
    if "bonuses" in payload and isinstance(payload["bonuses"], list):
        parsed_bonuses: dict[tuple[str, str], dict[tuple[Position, str], float]] = {}
        for item in payload["bonuses"]:
            if not isinstance(item, dict):
                continue
            own_t = str(item.get("own_tactic", "")).upper()
            opp_t = str(item.get("opp_tactic", "")).upper()
            pos_str = str(item.get("position", "")).upper()
            sk = str(item.get("skill", "")).upper()
            if own_t and opp_t and pos_str and sk in {"TK", "PS", "SH"}:
                bucket = parsed_bonuses.setdefault((own_t, opp_t), {})
                bucket[(Position(pos_str), sk)] = float(item.get("bonus", 0.0))
        base.bonuses = parsed_bonuses
    adapted = apply_engine_mode_to_tactics(base, engine_mode)
    raw_quotas = payload.get("natural_quotas")
    if isinstance(raw_quotas, dict) and raw_quotas:
        allowed_positions = (
            set(legacy_fifa_formation_policy().allowed_positions)
            if str(engine_mode).upper() == "LEGACY"
            else set(Position)
        )
        filtered_quotas = {
            Position(p): int(q)
            for p, q in raw_quotas.items()
            if Position(p) in allowed_positions
        }
        if filtered_quotas:
            adapted.natural_quotas = filtered_quotas
    return adapted


def _auto_pick_lineup(
    team: Team, players: list[Player], rules: CompetitionRules | None = None
) -> TeamInput:
    """Fallback builder picking an eligible 4-4-2 style XI when a lineup was not manually submitted."""
    available = [p for p in players if p.inj == 0 and p.sus == 0 and p.fit >= 10]
    if len(available) < 11:
        raise MatchApplicationError(
            f"{team.abbr} no tiene 11 jugadores disponibles (sanos y sin sanción)."
        )
    is_legacy = rules is not None and rules.engine_mode == "LEGACY"
    bench_cap = rules.formation_policy.max_bench if rules is not None else 12
    bench_min = rules.formation_policy.min_bench if rules is not None else 5
    bench_limit = max(bench_min, min(bench_cap, 12))

    gk = max(available, key=lambda p: (p.st, -p.sh))
    pool = [p for p in available if p.id != gk.id]
    defs = sorted(pool, key=lambda p: (p.tk, p.vel), reverse=True)[:4]
    pool = [p for p in pool if p not in defs]
    fwds = sorted(pool, key=lambda p: (p.sh, p.vel), reverse=True)[:2]
    pool = [p for p in pool if p not in fwds]
    mids = sorted(pool, key=lambda p: (p.ps, p.sm), reverse=True)[:4]
    used_ids = {gk.id, *(p.id for p in defs), *(p.id for p in mids), *(p.id for p in fwds)}
    bench_pool = [p for p in available if p.id not in used_ids][:bench_limit]

    if is_legacy:
        starters = [
            LineupSlot(gk.id, Position.GK),
            *(LineupSlot(d.id, Position.DF) for d in defs),
            *(LineupSlot(m.id, Position.MF) for m in mids),
            LineupSlot(fwds[0].id, Position.FW),
            LineupSlot(fwds[1].id, Position.FW),
        ]
    else:
        starters = [
            LineupSlot(gk.id, Position.GK),
            LineupSlot(defs[0].id, Position.LI),
            LineupSlot(defs[1].id, Position.DF),
            LineupSlot(defs[2].id, Position.DF),
            LineupSlot(defs[3].id, Position.LD),
            LineupSlot(mids[0].id, Position.MI),
            LineupSlot(mids[1].id, Position.DM),
            LineupSlot(mids[2].id, Position.MF),
            LineupSlot(mids[3].id, Position.MD),
            LineupSlot(fwds[0].id, Position.FW),
            LineupSlot(fwds[1].id, Position.FW),
        ]
    bench = [
        LineupSlot(
            p.id,
            Position.GK
            if p.st >= max(p.tk, p.ps, p.sh) + 3
            else (
                Position.DF
                if p.tk >= p.ps and p.tk >= p.sh
                else (Position.FW if p.sh > p.ps and p.sh > p.tk else Position.MF)
            ),
        )
        for p in bench_pool
    ]
    return TeamInput(
        team_id=team.id,
        abbr=team.abbr,
        full_name=team.full_name,
        tactic="N",
        starters=starters,
        bench=bench,
        pk_taker_id=fwds[0].id,
        orders=[],
        manager_name=(team.manager_name or "").strip() or None,
    )


def _lineup_row_to_team_input(team: Team, lineup: Lineup) -> TeamInput:
    starters = [
        LineupSlot(player_id=item["player_id"], position=Position(item["position"]))
        for item in lineup.starters_json
    ]
    bench = [
        LineupSlot(player_id=item["player_id"], position=Position(item["position"]))
        for item in lineup.subs_json
    ]
    return TeamInput(
        team_id=team.id,
        abbr=team.abbr,
        full_name=team.full_name,
        tactic=lineup.tactic_code,
        starters=starters,
        bench=bench,
        pk_taker_id=lineup.pk_taker_id,
        orders=list(lineup.raw_orders_json or []),
        manager_name=(team.manager_name or "").strip() or None,
        aggression=int(getattr(lineup, "aggression", 10)),
    )


async def execute_and_apply_match(
    db: AsyncSession,
    match_id: str,
    seed: int | None = None,
    auto_fill_missing_lineups: bool = True,
    *,
    allow_queued: bool = False,
) -> tuple[Match, MatchResult | None]:
    """Simulate and atomically apply match projections to players and standings (idempotent)."""
    stmt = select(Match).where(Match.id == match_id).with_for_update()
    match = (await db.execute(stmt)).scalar_one_or_none()
    if match is None:
        raise MatchApplicationError(f"Partido '{match_id}' no encontrado.")

    if match.applied_at is not None or match.status == "APPLIED":
        existing_meta = (
            dict(match.stats_summary_json) if isinstance(match.stats_summary_json, dict) else {}
        )
        integ = dict(existing_meta.get("integrity") or {})
        integ["blocked_resim_attempts"] = int(integ.get("blocked_resim_attempts", 0)) + 1
        integ["last_blocked_attempt_utc"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        existing_meta["integrity"] = integ
        match.stats_summary_json = existing_meta
        await db.commit()
        return match, None

    if not allow_queued and match.status in ("QUEUED", "SIMULATING"):
        raise MatchApplicationError(
            "El partido ya está en cola o en simulación activa."
        )

    comp = (
        await db.execute(
            select(Competition).where(Competition.id == match.competition_id).with_for_update()
        )
    ).scalar_one()
    season = (await db.execute(select(Season).where(Season.id == comp.season_id))).scalar_one()
    league = (await db.execute(select(League).where(League.id == season.league_id))).scalar_one()

    cur_match_meta = (
        match.stats_summary_json if isinstance(match.stats_summary_json, dict) else {}
    )
    is_first_leg_of_two = (
        int(cur_match_meta.get("total_legs") or 1) == 2
        and int(cur_match_meta.get("leg") or 1) == 1
    )
    eff_extra_time = (
        False
        if is_first_leg_of_two
        else bool(
            cur_match_meta["extra_time"]
            if "extra_time" in cur_match_meta
            else comp.extra_time_enabled
        )
    )
    eff_penalties = (
        False
        if is_first_leg_of_two
        else bool(
            cur_match_meta["penalties"]
            if "penalties" in cur_match_meta
            else comp.penalties_enabled
        )
    )
    rules = rules_from_json(
        league.rules_json,
        extra_time=eff_extra_time,
        penalties=eff_penalties,
    )
    tactic_matrix: TacticsMatrix | None = None
    if league.tactic_set_id:
        ts = (
            await db.execute(select(TacticSet).where(TacticSet.id == league.tactic_set_id))
        ).scalar_one_or_none()
        if ts is not None:
            tactic_matrix = deserialize_tactics_matrix(
                ts.tactics_json, engine_mode=rules.engine_mode
            )

    home_team = (await db.execute(select(Team).where(Team.id == match.home_team_id))).scalar_one()
    away_team = (await db.execute(select(Team).where(Team.id == match.away_team_id))).scalar_one()

    # Acquire player row locks in deterministic team_id order to prevent ABBA deadlocks
    players_by_team_locked: dict[str, list[Player]] = {}
    for tid in sorted({home_team.id, away_team.id}):
        players_by_team_locked[tid] = list(
            (
                await db.execute(
                    select(Player)
                    .where(Player.team_id == tid)
                    .order_by(Player.id)
                    .with_for_update()
                )
            )
            .scalars()
            .all()
        )
    home_players = players_by_team_locked.get(home_team.id, [])
    away_players = players_by_team_locked.get(away_team.id, [])

    home_lineup = (
        await db.execute(
            select(Lineup).where(Lineup.match_id == match.id, Lineup.team_id == home_team.id)
        )
    ).scalar_one_or_none()
    away_lineup = (
        await db.execute(
            select(Lineup).where(Lineup.match_id == match.id, Lineup.team_id == away_team.id)
        )
    ).scalar_one_or_none()

    if home_lineup is None:
        if not auto_fill_missing_lineups:
            raise MatchApplicationError(f"{home_team.abbr} no ha enviado alineación.")
        home_input = _auto_pick_lineup(home_team, home_players, rules=rules)
    else:
        home_input = _lineup_row_to_team_input(home_team, home_lineup)

    if away_lineup is None:
        if not auto_fill_missing_lineups:
            raise MatchApplicationError(f"{away_team.abbr} no ha enviado alineación.")
        away_input = _auto_pick_lineup(away_team, away_players, rules=rules)
    else:
        away_input = _lineup_row_to_team_input(away_team, away_lineup)

    player_map = {p.id: orm_player_to_engine(p) for p in [*home_players, *away_players]}
    orm_player_by_id = {p.id: p for p in [*home_players, *away_players]}

    lineup_hash = compute_lineup_commitment_hash(home_input, away_input)
    roster_hash = compute_roster_pre_match_hash(home_players, away_players)
    canonical_seed = derive_canonical_match_seed(
        competition_id=comp.id,
        match_id=match.id,
        round_number=match.round_number,
        home_team_id=home_team.id,
        away_team_id=away_team.id,
        lineup_hash=lineup_hash,
        roster_hash=roster_hash,
    )
    if seed is not None:
        chosen_seed = int(seed)
        seed_mode = (
            "CANONICAL-HMAC-SHA256" if chosen_seed == canonical_seed else "MANUAL-SEED-OVERRIDE"
        )
    elif match.seed is not None:
        chosen_seed = int(match.seed)
        seed_mode = (
            "CANONICAL-HMAC-SHA256" if chosen_seed == canonical_seed else "MANUAL-SEED-OVERRIDE"
        )
    else:
        chosen_seed = canonical_seed
        seed_mode = "CANONICAL-HMAC-SHA256"

    # Determine competition-wide simulation sequence & previous match seal
    applied_matches = (
        await db.execute(
            select(Match).where(
                Match.competition_id == comp.id,
                Match.id != match.id,
                Match.status == "APPLIED",
            )
        )
    ).scalars().all()

    max_seq = 0
    prev_seal = GENESIS_SEAL
    prior_agg_home = 0
    prior_agg_away = 0
    allow_aggregate_et_pk = False
    cur_meta = match.stats_summary_json if isinstance(match.stats_summary_json, dict) else {}
    is_second_leg_of_two = (
        int(cur_meta.get("total_legs") or 1) == 2
        and int(cur_meta.get("leg") or 2) == 2
    )

    for am in applied_matches:
        am_meta = am.stats_summary_json if isinstance(am.stats_summary_json, dict) else {}
        am_integ = am_meta.get("integrity") if isinstance(am_meta.get("integrity"), dict) else {}
        am_seq = int(am_integ.get("simulation_seq", 0))
        if am_seq > max_seq:
            max_seq = am_seq
            prev_seal = str(am_integ.get("integrity_seal") or GENESIS_SEAL)
        if (
            is_second_leg_of_two
            and not allow_aggregate_et_pk
            and int(am_meta.get("total_legs") or 1) == 2
            and int(am_meta.get("leg") or 1) == 1
        ):
            same_stage = str(am_meta.get("stage") or "") == str(cur_meta.get("stage") or "")
            if cur_meta.get("tie_code") and am_meta.get("tie_code"):
                same_tie = am_meta.get("tie_code") == cur_meta.get("tie_code")
            else:
                same_tie = (
                    cur_meta.get("tie_index") is not None
                    and am_meta.get("tie_index") == cur_meta.get("tie_index")
                )
            if same_stage and same_tie:
                if am.home_team_id == home_team.id and am.away_team_id == away_team.id:
                    prior_agg_home = int(am.home_score)
                    prior_agg_away = int(am.away_score)
                    allow_aggregate_et_pk = True
                elif am.home_team_id == away_team.id and am.away_team_id == home_team.id:
                    prior_agg_home = int(am.away_score)
                    prior_agg_away = int(am.home_score)
                    allow_aggregate_et_pk = True
    simulation_seq = max(len(applied_matches), max_seq) + 1

    result = simulate_match(
        MatchInput(
            match_id=match.id,
            home=home_input,
            away=away_input,
            players=player_map,
            rules=rules,
            tactics_matrix=tactic_matrix,
            referee_name=pick_referee_name(chosen_seed, match.id),
            prior_agg_home=prior_agg_home,
            prior_agg_away=prior_agg_away,
            allow_aggregate_et_pk=allow_aggregate_et_pk,
        ),
        seed=chosen_seed,
    )

    events_digest = compute_events_digest(
        result.events,
        result.home.score,
        result.away.score,
        result.home.shootout_score,
        result.away.shootout_score,
    )
    integrity_seal = compute_integrity_seal(
        match_id=match.id,
        competition_id=comp.id,
        round_number=match.round_number,
        home_score=result.home.score,
        away_score=result.away.score,
        seed=result.seed,
        seed_mode=seed_mode,
        simulation_seq=simulation_seq,
        prev_seal=prev_seal,
        lineup_hash=lineup_hash,
        roster_hash=roster_hash,
        events_digest=events_digest,
    )

    # Persist match summary & timeline events
    now_utc = datetime.now(UTC)
    match.seed = result.seed
    match.home_score = result.home.score
    match.away_score = result.away.score
    match.pen_home = result.home.shootout_score
    match.pen_away = result.away.shootout_score
    match.status = "APPLIED"
    match.applied_at = now_utc
    existing_meta = (
        dict(match.stats_summary_json) if isinstance(match.stats_summary_json, dict) else {}
    )
    # Capture pre-match player attributes before post-match progression mutates orm_player rows
    player_snapshots = {
        pid: {
            "st": int(op.st),
            "tk": int(op.tk),
            "ps": int(op.ps),
            "sh": int(op.sh),
            "sm": int(op.sm),
            "vel": int(op.vel),
            "ag": int(op.ag),
        }
        for pid, op in orm_player_by_id.items()
    }
    max_subs_allowed = rules.max_subs_regular + (
        rules.extra_time_extra_sub if result.went_to_extra_time else 0
    )
    match.stats_summary_json = {
        **existing_meta,
        "engine_mode": rules.engine_mode,
        "max_subs_allowed": max_subs_allowed,
        "player_snapshots": player_snapshots,
        "mom_player_id": result.mom_player_id,
        "went_to_extra_time": result.went_to_extra_time,
        "went_to_penalties": result.went_to_penalties,
        "integrity": {
            "version": "ESMS-SEC-1.0",
            "integrity_seal": integrity_seal,
            "prev_seal": prev_seal,
            "simulation_seq": simulation_seq,
            "generation_count": 1,
            "blocked_resim_attempts": 0,
            "seed": result.seed,
            "canonical_seed": canonical_seed,
            "seed_mode": seed_mode,
            "is_canonical_seed": bool(result.seed == canonical_seed),
            "lineup_commitment_hash": lineup_hash,
            "roster_pre_match_hash": roster_hash,
            "events_digest": events_digest,
            "sealed_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "home": {
            "shots": result.home.shots,
            "shots_on": result.home.shots_on,
            "fouls": result.home.fouls,
            "corners": result.home.corners,
            "xg": result.home.xg,
            "possession_pct": result.home.possession_pct,
            "subs_used": result.home.subs_used,
            "sub_windows_used": result.home.sub_windows_used,
            "lane_chances": result.home.lane_chances,
        },
        "away": {
            "shots": result.away.shots,
            "shots_on": result.away.shots_on,
            "fouls": result.away.fouls,
            "corners": result.away.corners,
            "xg": result.away.xg,
            "possession_pct": result.away.possession_pct,
            "subs_used": result.away.subs_used,
            "sub_windows_used": result.away.sub_windows_used,
            "lane_chances": result.away.lane_chances,
        },
    }

    for ev in result.events:
        db.add(
            MatchEventRow(
                match_id=match.id,
                seq=ev.seq,
                phase=ev.phase.value,
                minute=ev.minute,
                added_minute=ev.added_minute,
                event_type=ev.event_type.value,
                team_abbr=ev.team_abbr,
                primary_player_id=ev.primary_player_id,
                primary_player_name=ev.primary_player_name,
                secondary_player_id=ev.secondary_player_id,
                secondary_player_name=ev.secondary_player_name,
                zone=ev.lane.value if ev.lane else None,
                xg=ev.xg,
                payload_json=ev.payload,
                commentary=ev.commentary,
            )
        )

    # Apply player projections & career stats
    for team_id, team_res in ((home_team.id, result.home), (away_team.id, result.away)):
        for pr in team_res.player_results:
            db.add(
                MatchPlayerStatRow(
                    match_id=match.id,
                    player_id=pr.player_id,
                    team_id=team_id,
                    start_pos=pr.start_pos.value,
                    end_pos=pr.end_pos.value,
                    started=pr.started,
                    subbed_in=pr.subbed_in,
                    minutes=pr.minutes,
                    rating=pr.rating,
                    is_mom=pr.is_mom,
                    xg=pr.xg,
                    xa=pr.xa,
                    sav=pr.saves,
                    con=pr.conceded,
                    ktk=pr.tackles,
                    kps=pr.keypasses,
                    sht=pr.shots,
                    sot=pr.shots_on,
                    gls=pr.goals,
                    ass=pr.assists,
                    yel=pr.yellow_cards,
                    red=pr.red_cards,
                    dp_earned=pr.dp_earned,
                    ab_deltas_json=pr.ab_deltas,
                    end_fit=pr.end_fit,
                )
            )
            orm_p = orm_player_by_id[pr.player_id]
            prev_gam = orm_p.gam
            new_gam = prev_gam + pr.gam_delta
            if pr.minutes > 0 and new_gam > 0:
                orm_p.rat_avg = round(((orm_p.rat_avg * prev_gam) + pr.rating) / new_gam, 2)
            orm_p.gam = new_gam
            orm_p.sub += pr.sub_delta
            orm_p.min_played += pr.minutes
            if pr.is_mom:
                orm_p.mom += 1
            orm_p.sav += pr.saves
            orm_p.con += pr.conceded
            orm_p.ktk += pr.tackles
            orm_p.kps += pr.keypasses
            orm_p.sht += pr.shots
            orm_p.sot += pr.shots_on
            orm_p.gls += pr.goals
            orm_p.ass += pr.assists
            prev_inj = int(orm_p.inj)
            prev_sus = int(orm_p.sus)
            orm_p.dp = pr.dp_after
            orm_p.sus = pr.sus_after
            if pr.injured:
                orm_p.inj += pr.injury_duration
            orm_p.fit = pr.end_fit

            # Mark newly earned suspensions/injuries from this match so the immediate
            # post-match updtr preserves them intact for the next matchday (classic ESMS order).
            earned_new_sus = pr.sus_after > prev_sus
            earned_new_inj = bool(pr.injured and pr.injury_duration > 0) or (int(orm_p.inj) > prev_inj)
            if earned_new_sus or earned_new_inj:
                next_meta = dict(orm_p.legacy_meta_json or {})
                if earned_new_sus:
                    next_meta["updtr_skip_sus_match_id"] = match.id
                if earned_new_inj:
                    next_meta["updtr_skip_inj_match_id"] = match.id
                orm_p.legacy_meta_json = next_meta

            prog = apply_player_match_progression(
                orm_player_to_engine(orm_p),
                st_ab_delta=pr.ab_deltas["st_ab"],
                tk_ab_delta=pr.ab_deltas["tk_ab"],
                ps_ab_delta=pr.ab_deltas["ps_ab"],
                sh_ab_delta=pr.ab_deltas["sh_ab"],
                ab_cfg=rules.ab_config,
            )
            orm_p.st = prog["st"]
            orm_p.tk = prog["tk"]
            orm_p.ps = prog["ps"]
            orm_p.sh = prog["sh"]
            orm_p.st_ab = prog["st_ab"]
            orm_p.tk_ab = prog["tk_ab"]
            orm_p.ps_ab = prog["ps_ab"]
            orm_p.sh_ab = prog["sh_ab"]

    # Update standings atomically (regular-season/group matches only; keep league table intact during postseason playoffs & knockout rounds)
    stage_str = str(existing_meta.get("stage") or "")
    is_knockout_match = (
        bool(existing_meta.get("is_postseason_playoff"))
        or comp.format in ("KNOCKOUT_SINGLE", "KNOCKOUT_DOUBLE")
        or (
            comp.format == "GROUPS_THEN_KNOCKOUT"
            and not existing_meta.get("group")
            and stage_str not in ("", "Fase de Grupos", "Liga Regular")
        )
    )
    if not is_knockout_match:
        await _update_standings_for_match(
            db=db,
            competition_id=comp.id,
            home_id=home_team.id,
            away_id=away_team.id,
            home_goals=result.home.score,
            away_goals=result.away.score,
        )
    await db.commit()
    return match, result


async def _update_standings_for_match(
    db: AsyncSession,
    competition_id: str,
    home_id: str,
    away_id: str,
    home_goals: int,
    away_goals: int,
) -> None:
    for team_id, gf, ga in ((home_id, home_goals, away_goals), (away_id, away_goals, home_goals)):
        row = (
            await db.execute(
                select(Standing)
                .where(Standing.competition_id == competition_id, Standing.team_id == team_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if row is None:
            row = Standing(
                competition_id=competition_id,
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
            db.add(row)
        row.played += 1
        row.gf += gf
        row.ga += ga
        row.gd = row.gf - row.ga
        if gf > ga:
            row.won += 1
            row.points += 3
            res_char = "W"
        elif gf == ga:
            row.drawn += 1
            row.points += 1
            res_char = "D"
        else:
            row.lost += 1
            res_char = "L"
        row.form_last_5 = (row.form_last_5 + res_char)[-5:]


async def tick_league_round_recovery(db: AsyncSession, league_id: str) -> dict[str, int]:
    """Advance fitness, suspensions, and injury recovery between matchdays."""
    league = (await db.execute(select(League).where(League.id == league_id))).scalar_one_or_none()
    if league is None:
        raise MatchApplicationError("Liga no encontrada.")
    rules = rules_from_json(league.rules_json)

    domestic_ids = set(
        (await db.execute(select(Team.id).where(Team.league_id == league_id))).scalars().all()
    )
    if domestic_ids:
        all_team_ids = list(domestic_ids)
    else:
        # Cup competition: only recover clubs active in the latest played round (exclude previously eliminated teams)
        cup_seasons = (
            await db.execute(select(Season.id).where(Season.league_id == league_id))
        ).scalars().all()
        cup_comp_ids = (
            (
                await db.execute(
                    select(Competition.id).where(Competition.season_id.in_(cup_seasons))
                )
            )
            .scalars()
            .all()
            if cup_seasons
            else []
        )
        cup_matches = (
            (
                await db.execute(
                    select(Match).where(
                        Match.competition_id.in_(cup_comp_ids), Match.status == "APPLIED"
                    )
                )
            )
            .scalars()
            .all()
            if cup_comp_ids
            else []
        )
        if cup_matches:
            max_rnd = max(int(m.round_number) for m in cup_matches)
            active_cup_ids = {
                tid
                for m in cup_matches
                if int(m.round_number) == max_rnd
                for tid in (m.home_team_id, m.away_team_id)
            }
            all_team_ids = list(active_cup_ids)
        else:
            participant_ids = set(
                league.rules_json.get("participant_team_ids", [])
                if isinstance(league.rules_json, dict)
                else []
            )
            all_team_ids = list(participant_ids)
    players = (
        list(
            (
                await db.execute(
                    select(Player)
                    .where(Player.team_id.in_(all_team_ids))
                    .order_by(Player.team_id, Player.id)
                    .with_for_update()
                )
            )
            .scalars()
            .all()
        )
        if all_team_ids
        else []
    )
    latest_match_id_by_team: dict[str, str] = {}
    if all_team_ids:
        from sqlalchemy import or_

        team_matches = (
            await db.execute(
                select(Match).where(
                    Match.status == "APPLIED",
                    or_(
                        Match.home_team_id.in_(all_team_ids),
                        Match.away_team_id.in_(all_team_ids),
                    ),
                )
            )
        ).scalars().all()
        epoch_min = datetime.min.replace(tzinfo=UTC)
        best_sort: dict[str, tuple[datetime, int, str]] = {}
        for tm in team_matches:
            st = (_as_utc(tm.applied_at) or epoch_min, int(tm.round_number), str(tm.id))
            for tid in (tm.home_team_id, tm.away_team_id):
                if tid in all_team_ids and (tid not in best_sort or st > best_sort[tid]):
                    best_sort[tid] = st
                    latest_match_id_by_team[tid] = tm.id

    recovered_inj = 0
    ended_sus = 0
    for p in players:
        meta = dict(p.legacy_meta_json or {})
        latest_mid = latest_match_id_by_team.get(p.team_id)
        skip_sus = bool(latest_mid and meta.get("updtr_skip_sus_match_id") == latest_mid)
        skip_inj = bool(latest_mid and meta.get("updtr_skip_inj_match_id") == latest_mid)
        meta_dirty = False
        if "updtr_skip_sus_match_id" in meta:
            meta.pop("updtr_skip_sus_match_id", None)
            meta_dirty = True
        if "updtr_skip_inj_match_id" in meta:
            meta.pop("updtr_skip_inj_match_id", None)
            meta_dirty = True
        if meta_dirty:
            p.legacy_meta_json = meta

        if p.sus > 0 and not skip_sus:
            p.sus -= 1
            if p.sus == 0:
                ended_sus += 1
        if p.inj > 0:
            if not skip_inj:
                p.inj -= 1
                if p.inj == 0:
                    p.fit = rules.updtr_fitness_after_injury
                    recovered_inj += 1
        else:
            p.fit = min(100, p.fit + rules.updtr_fitness_gain)
    now = datetime.now(UTC)
    if all_team_ids:
        teams_to_mark = (
            await db.execute(select(Team).where(Team.id.in_(all_team_ids)))
        ).scalars().all()
        for t in teams_to_mark:
            t.last_updtr_label = str(league.name)[:160]
            t.last_updtr_mode = "FULL"
            t.last_updtr_at = now
            t.last_full_updtr_at = now
    await db.commit()
    return {"players_ticked": len(players), "injuries_cleared": recovered_inj, "suspensions_cleared": ended_sus}


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _format_updtr_event_label(
    league_name: str,
    comp_name: str,
    comp_format: str,
    round_number: int,
    meta: dict[str, Any] | None,
) -> str:
    m_meta = meta if isinstance(meta, dict) else {}
    raw_stage = re.sub(r"\s{2,}", " ", str(m_meta.get("stage") or "")).strip()
    base_name = re.sub(r"\s{2,}", " ", (league_name or comp_name or "Competición")).strip()
    if raw_stage in ("", "Liga Regular", "Jornada Manual") and comp_format in (
        "LEAGUE",
        "LEAGUE_SINGLE",
        "LEAGUE_DOUBLE",
        "GROUPS_THEN_KNOCKOUT",
    ):
        return f"{base_name} · J{round_number}"
    if raw_stage == "Fase de Grupos":
        return f"{base_name} · Grupos J{round_number}"
    if raw_stage:
        raw_leg = m_meta.get("leg")
        total_legs = int(m_meta.get("total_legs") or 1)
        leg_suffix = (
            " (Ida)"
            if total_legs > 1 and raw_leg == 1
            else (" (Vuelta)" if total_legs > 1 and raw_leg == 2 else "")
        )
        return f"{base_name} · {raw_stage}{leg_suffix}"
    return f"{base_name} · J{round_number}"


def _resolve_team_crest_fast(team: Team, league: League | None, players: list[Player]) -> str | None:
    if isinstance(team.crest_url, str) and team.crest_url.strip():
        return team.crest_url.strip()
    if league is not None and isinstance(league.rules_json, dict):
        tc = league.rules_json.get("team_crests")
        if isinstance(tc, dict):
            url = tc.get(team.id)
            if isinstance(url, str) and url.strip():
                return url.strip()
    for p in players:
        meta = p.legacy_meta_json if isinstance(p.legacy_meta_json, dict) else {}
        c = meta.get("crest_url")
        if isinstance(c, str) and c.strip():
            return c.strip()
    return None


async def _collect_updtr_state(db: AsyncSession) -> dict[str, Any]:
    leagues = (await db.execute(select(League).order_by(League.name))).scalars().all()
    league_by_id = {lg.id: lg for lg in leagues}
    rules_by_league_id = {lg.id: rules_from_json(lg.rules_json) for lg in leagues}

    seasons = (await db.execute(select(Season))).scalars().all()
    season_by_id = {s.id: s for s in seasons}
    comps = (await db.execute(select(Competition))).scalars().all()
    comp_by_id = {c.id: c for c in comps}

    teams = (await db.execute(select(Team).order_by(Team.abbr, Team.full_name))).scalars().all()
    all_players = (await db.execute(select(Player).order_by(Player.name))).scalars().all()
    players_by_team: dict[str, list[Player]] = {}
    for p in all_players:
        players_by_team.setdefault(p.team_id, []).append(p)

    applied_matches = (
        await db.execute(select(Match).where(Match.status == "APPLIED"))
    ).scalars().all()

    latest_match_by_team: dict[str, dict[str, Any]] = {}
    team_match_history: dict[str, list[tuple[tuple[datetime, int, str], str, datetime, str]]] = {}
    event_buckets: dict[str, dict[str, Any]] = {}
    epoch_min = datetime.min.replace(tzinfo=UTC)

    for m in applied_matches:
        comp = comp_by_id.get(m.competition_id)
        season = season_by_id.get(comp.season_id) if comp else None
        lg = league_by_id.get(season.league_id) if season else None
        lg_name = lg.name if lg else ""
        lg_id = lg.id if lg else ""
        comp_name = comp.name if comp else ""
        comp_fmt = comp.format if comp else "LEAGUE"
        lg_rules_dict = lg.rules_json if (lg and isinstance(lg.rules_json, dict)) else {}
        comp_type = str(lg_rules_dict.get("competition_type") or "").upper()
        if not comp_type:
            comp_type = (
                "CUP"
                if comp_fmt in ("GROUPS_THEN_KNOCKOUT", "KNOCKOUT_SINGLE", "KNOCKOUT_DOUBLE")
                else "LEAGUE"
            )
        ev_label = _format_updtr_event_label(
            lg_name, comp_name, comp_fmt, m.round_number, m.stats_summary_json
        )
        ev_key = f"{m.competition_id}:r{m.round_number}"
        m_applied = _as_utc(m.applied_at) or epoch_min
        sort_tuple = (m_applied, int(m.round_number), str(m.id))

        for tid in (m.home_team_id, m.away_team_id):
            team_match_history.setdefault(tid, []).append((sort_tuple, ev_key, m_applied, m.id))
            prev = latest_match_by_team.get(tid)
            if prev is None or sort_tuple > prev["sort_tuple"]:
                latest_match_by_team[tid] = {
                    "match_id": m.id,
                    "label": ev_label,
                    "event_key": ev_key,
                    "applied_at": _as_utc(m.applied_at),
                    "sort_tuple": sort_tuple,
                }

        bucket = event_buckets.get(ev_key)
        if bucket is None:
            event_buckets[ev_key] = {
                "event_key": ev_key,
                "label": ev_label,
                "league_id": lg_id,
                "league_name": lg_name or comp_name,
                "comp_name": comp_name,
                "competition_type": comp_type,
                "competition_id": m.competition_id,
                "round_number": int(m.round_number),
                "applied_at": _as_utc(m.applied_at),
                "team_ids": [m.home_team_id, m.away_team_id],
            }
        else:
            for tid in (m.home_team_id, m.away_team_id):
                if tid not in bucket["team_ids"]:
                    bucket["team_ids"].append(tid)
            if m_applied > (bucket["applied_at"] or epoch_min):
                bucket["applied_at"] = _as_utc(m.applied_at)

    team_rows: list[dict[str, Any]] = []
    team_info_map: dict[str, dict[str, Any]] = {}
    team_obj_map = {t.id: t for t in teams}
    pending_keys_by_team: dict[str, list[str]] = {}

    for t in teams:
        lg = league_by_id.get(t.league_id)
        rules = rules_by_league_id.get(t.league_id) or CompetitionRules()
        t_players = players_by_team.get(t.id, [])
        lm = latest_match_by_team.get(t.id)
        full_at = _as_utc(t.last_full_updtr_at)
        lm_at = lm["applied_at"] if lm else None
        pending = bool(lm is not None and (full_at is None or (lm_at or epoch_min) > full_at))
        hist = sorted(
            team_match_history.get(t.id, []),
            key=lambda item: item[0],
            reverse=True,
        )
        p_keys: list[str] = []
        p_mids_rev: list[str] = []
        for _st, k, ma, mid in hist:
            if full_at is None or ma > full_at:
                if k not in p_keys:
                    p_keys.append(k)
                if mid not in p_mids_rev:
                    p_mids_rev.append(mid)
        pending_keys_by_team[t.id] = p_keys
        pending_mids = list(reversed(p_mids_rev))

        row = {
            "team_id": t.id,
            "abbr": t.abbr,
            "full_name": t.full_name,
            "league_id": t.league_id,
            "league_name": lg.name if lg else "",
            "crest_url": _resolve_team_crest_fast(t, lg, t_players),
            "updtr_fitness_gain": int(rules.updtr_fitness_gain),
            "updtr_fitness_after_injury": int(rules.updtr_fitness_after_injury),
            "last_match_id": lm["match_id"] if lm else None,
            "last_match_label": lm["label"] if lm else None,
            "last_match_event_key": lm["event_key"] if lm else None,
            "last_match_at": lm_at,
            "last_updtr_label": t.last_updtr_label,
            "last_updtr_mode": t.last_updtr_mode,
            "last_updtr_at": _as_utc(t.last_updtr_at),
            "last_full_updtr_at": full_at,
            "pending_updtr": pending,
            "pending_matches_count": len(p_keys),
            "pending_match_ids": pending_mids,
            "total_players": len(t_players),
            "fatigued_count": sum(1 for p in t_players if p.fit < 100),
            "injured_count": sum(1 for p in t_players if p.inj > 0),
            "suspended_count": sum(1 for p in t_players if p.sus > 0),
        }
        team_rows.append(row)
        team_info_map[t.id] = row

    sorted_events = sorted(
        event_buckets.values(),
        key=lambda b: (b["applied_at"] or epoch_min, b["round_number"], b["event_key"]),
        reverse=True,
    )[:15]
    recent_events: list[dict[str, Any]] = []
    for ev in sorted_events:
        pending_tids = [
            tid
            for tid in ev["team_ids"]
            if ev["event_key"] in pending_keys_by_team.get(tid, ())
        ]
        recent_events.append({**ev, "pending_team_ids": pending_tids})

    return {
        "teams": team_rows,
        "recent_events": recent_events,
        "event_buckets": event_buckets,
        "pending_keys_by_team": pending_keys_by_team,
        "league_by_id": league_by_id,
        "team_info_map": team_info_map,
        "team_obj_map": team_obj_map,
        "players_by_team": players_by_team,
        "rules_by_league_id": rules_by_league_id,
    }


def _sanitize_folder_name(name: str) -> str:
    """Normalize a competition or league name into a safe cross-platform ZIP folder segment."""
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", str(name or "")).strip().strip(".")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or "Sin_Liga"


async def plan_updtr_roster_folders(
    db: AsyncSession,
    *,
    event_keys: list[str] | None = None,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Assign every team to exactly one folder (active cup/event or origin domestic league)."""
    state = await _collect_updtr_state(db)
    event_buckets: dict[str, dict[str, Any]] = state["event_buckets"]
    team_info_map: dict[str, dict[str, Any]] = state["team_info_map"]
    epoch_min = datetime.min.replace(tzinfo=UTC)

    selected_keys = list(
        dict.fromkeys(str(k).strip() for k in (event_keys or []) if str(k).strip() in event_buckets)
    )
    assigned: dict[str, str] = {}

    if selected_keys:
        selected_events = sorted(
            (event_buckets[k] for k in selected_keys),
            key=lambda b: (b["applied_at"] or epoch_min, b["round_number"], b["event_key"]),
            reverse=True,
        )
        for ev in selected_events:
            folder = _sanitize_folder_name(ev.get("league_name") or ev.get("comp_name") or "Evento")
            for tid in ev["team_ids"]:
                if tid in team_info_map and tid not in assigned:
                    assigned[tid] = folder
    else:
        any_pending = any(info["pending_updtr"] for info in team_info_map.values())
        if any_pending:
            pending_keys_by_team: dict[str, list[str]] = state.get("pending_keys_by_team", {})
            for tid, info in team_info_map.items():
                if not info["pending_updtr"]:
                    continue
                cand_keys = pending_keys_by_team.get(tid) or (
                    [info["last_match_event_key"]] if info.get("last_match_event_key") else []
                )
                chosen_ev: dict[str, Any] | None = None
                for k in cand_keys:
                    ev_cand = event_buckets.get(k)
                    if ev_cand is None:
                        continue
                    is_cup_or_ext = ev_cand.get("competition_type") == "CUP" or (
                        ev_cand.get("league_id") and ev_cand.get("league_id") != info.get("league_id")
                    )
                    if is_cup_or_ext:
                        chosen_ev = ev_cand
                        break
                    if chosen_ev is None:
                        chosen_ev = ev_cand
                if chosen_ev is not None:
                    assigned[tid] = _sanitize_folder_name(
                        chosen_ev.get("league_name")
                        or chosen_ev.get("comp_name")
                        or info.get("league_name")
                        or "Evento"
                    )
        else:
            updtr_times = [
                info["last_updtr_at"]
                for info in team_info_map.values()
                if info.get("last_updtr_at") is not None
            ]
            latest_updtr_at = max(updtr_times) if updtr_times else None
            for tid, info in team_info_map.items():
                if info.get("last_updtr_mode") != "FULL":
                    continue
                ev = event_buckets.get(info.get("last_match_event_key") or "")
                if ev is None:
                    continue
                is_cup_or_external = ev.get("competition_type") == "CUP" or (
                    ev.get("league_id") and ev.get("league_id") != info.get("league_id")
                )
                if not is_cup_or_external:
                    continue
                t_at = info.get("last_updtr_at")
                if (
                    latest_updtr_at is None
                    or t_at is None
                    or abs((latest_updtr_at - t_at).total_seconds()) <= 86400
                ):
                    assigned[tid] = _sanitize_folder_name(
                        ev.get("league_name") or ev.get("comp_name") or "Copa"
                    )

    for tid, info in team_info_map.items():
        if tid not in assigned:
            assigned[tid] = _sanitize_folder_name(info.get("league_name") or "Sin_Liga")

    return assigned, state


async def get_updtr_overview(db: AsyncSession) -> dict[str, Any]:
    """Return global team roster update statuses and recently simulated events for updtr."""
    state = await _collect_updtr_state(db)
    return {"teams": state["teams"], "recent_events": state["recent_events"]}


async def apply_updtr(
    db: AsyncSession,
    *,
    team_ids: list[str],
    mode: str,
    dry_run: bool = False,
    fitness_gain_override: int | None = None,
    label_override: str | None = None,
) -> dict[str, Any]:
    """Preview or apply centralized updtr recovery (`FULL` for pending match teams, `FITNESS_ONLY` for rest)."""
    unique_ids = list(dict.fromkeys(str(tid) for tid in team_ids if str(tid).strip()))
    if not unique_ids:
        raise MatchApplicationError("Debes seleccionar al menos un equipo.")

    norm_mode = mode.strip().upper()
    if norm_mode not in ("FULL", "FITNESS_ONLY"):
        raise MatchApplicationError("Modo de updtr inválido (usa FULL o FITNESS_ONLY).")

    if not dry_run:
        sorted_lock_ids = sorted(unique_ids)
        await db.execute(
            select(Team.id)
            .where(Team.id.in_(sorted_lock_ids))
            .order_by(Team.id)
            .with_for_update()
        )
        await db.execute(
            select(Player.id)
            .where(Player.team_id.in_(sorted_lock_ids))
            .order_by(Player.team_id, Player.id)
            .with_for_update()
        )

    now = datetime.now(UTC)
    state = await _collect_updtr_state(db)
    team_info_map: dict[str, dict[str, Any]] = state["team_info_map"]
    team_obj_map: dict[str, Team] = state["team_obj_map"]
    players_by_team: dict[str, list[Player]] = state["players_by_team"]
    rules_by_league_id: dict[str, CompetitionRules] = state["rules_by_league_id"]

    missing = [tid for tid in unique_ids if tid not in team_info_map]
    if missing:
        raise MatchApplicationError(f"Equipo(s) no encontrados: {', '.join(missing)}")

    if norm_mode == "FULL":
        blocked_ids = [
            tid for tid in unique_ids if not team_info_map[tid]["pending_updtr"]
        ]
        if blocked_ids:
            blocked_names = [
                f"{team_info_map[tid]['abbr']} ({team_info_map[tid]['full_name']})"
                for tid in blocked_ids
            ]
            raise MatchApplicationError(
                "El modo completo (Fit + Lesiones -1 + Sanciones -1) solo se puede aplicar a equipos "
                "con un partido jugado pendiente de updtr. Equipos sin partido pendiente: "
                f"{', '.join(blocked_names)}. Para ellos solo está permitida la recuperación de Fitness."
            )

    changes: list[dict[str, Any]] = []
    team_results: list[dict[str, Any]] = []
    total_inj_cleared = 0
    total_sus_cleared = 0

    custom_label = (label_override or "").strip()

    for tid in unique_ids:
        info = team_info_map[tid]
        team_obj = team_obj_map[tid]
        rules = rules_by_league_id.get(team_obj.league_id) or CompetitionRules()
        eff_gain = (
            int(fitness_gain_override)
            if fitness_gain_override is not None
            else int(rules.updtr_fitness_gain)
        )
        t_players = players_by_team.get(tid, [])

        if norm_mode == "FULL":
            applied_label = custom_label or str(
                info["last_match_label"] or info["league_name"] or "Evento"
            )
        else:
            if custom_label:
                applied_label = (
                    custom_label
                    if custom_label.endswith("(+Fit)")
                    else f"{custom_label} (+Fit)"
                )
            else:
                prior_ctx = str(
                    info["last_updtr_label"]
                    or info["last_match_label"]
                    or "Plantilla inicial"
                )
                base_ctx = re.sub(r"\s*\(\+Fit\)\s*$", "", prior_ctx).strip()
                applied_label = f"{base_ctx} (+Fit)"

        t_affected = 0
        t_inj_cleared = 0
        t_sus_cleared = 0

        latest_mid = info.get("last_match_id")
        pending_mids: list[str] = list(
            info.get("pending_match_ids") or ([latest_mid] if latest_mid else [])
        )
        for p in t_players:
            fit_before = int(p.fit)
            inj_before = int(p.inj)
            sus_before = int(p.sus)
            meta = dict(p.legacy_meta_json or {})

            if norm_mode == "FULL":
                fit_cur = fit_before
                inj_cur = inj_before
                sus_cur = sus_before
                steps = pending_mids if pending_mids else [latest_mid]
                for step_mid in steps:
                    skip_sus = bool(step_mid and meta.get("updtr_skip_sus_match_id") == step_mid)
                    skip_inj = bool(step_mid and meta.get("updtr_skip_inj_match_id") == step_mid)
                    sus_next = (
                        sus_cur
                        if skip_sus
                        else (max(0, sus_cur - 1) if sus_cur > 0 else 0)
                    )
                    inj_next = (
                        inj_cur
                        if skip_inj
                        else (max(0, inj_cur - 1) if inj_cur > 0 else 0)
                    )
                    if inj_cur > 0 and inj_next == 0:
                        fit_next = int(rules.updtr_fitness_after_injury)
                    elif inj_cur > 0:
                        fit_next = fit_cur
                    else:
                        fit_next = min(100, fit_cur + eff_gain)
                    fit_cur, inj_cur, sus_cur = fit_next, inj_next, sus_next
                fit_after, inj_after, sus_after = fit_cur, inj_cur, sus_cur
            else:
                sus_after = sus_before
                inj_after = inj_before
                fit_after = fit_before if inj_before > 0 else min(100, fit_before + eff_gain)

            if not dry_run and norm_mode == "FULL":
                meta_dirty = False
                if "updtr_skip_sus_match_id" in meta:
                    meta.pop("updtr_skip_sus_match_id", None)
                    meta_dirty = True
                if "updtr_skip_inj_match_id" in meta:
                    meta.pop("updtr_skip_inj_match_id", None)
                    meta_dirty = True
                if meta_dirty:
                    p.legacy_meta_json = meta

            cleared_inj = inj_before > 0 and inj_after == 0
            cleared_sus = sus_before > 0 and sus_after == 0
            if cleared_inj:
                t_inj_cleared += 1
            if cleared_sus:
                t_sus_cleared += 1

            changed = fit_after != fit_before or inj_after != inj_before or sus_after != sus_before
            if changed:
                t_affected += 1
                notes: list[str] = []
                if cleared_inj:
                    notes.append("Alta médica")
                elif inj_after < inj_before:
                    notes.append("Lesión -1")
                if cleared_sus:
                    notes.append("Sanción cumplida")
                elif sus_after < sus_before:
                    notes.append("Sanción -1")
                if fit_after > fit_before and not cleared_inj:
                    notes.append(f"+{fit_after - fit_before} Fit")
                changes.append(
                    {
                        "player_id": p.id,
                        "player_name": p.name,
                        "team_id": tid,
                        "team_abbr": info["abbr"],
                        "fit_before": fit_before,
                        "fit_after": fit_after,
                        "inj_before": inj_before,
                        "inj_after": inj_after,
                        "sus_before": sus_before,
                        "sus_after": sus_after,
                        "status_note": " · ".join(notes) or "Actualizado",
                    }
                )

            if not dry_run:
                p.fit = fit_after
                p.inj = inj_after
                p.sus = sus_after

        if not dry_run:
            team_obj.last_updtr_label = str(applied_label)[:160]
            team_obj.last_updtr_mode = norm_mode
            team_obj.last_updtr_at = now
            if norm_mode == "FULL":
                team_obj.last_full_updtr_at = now

        total_inj_cleared += t_inj_cleared
        total_sus_cleared += t_sus_cleared
        team_results.append(
            {
                "team_id": tid,
                "abbr": info["abbr"],
                "full_name": info["full_name"],
                "applied_label": applied_label,
                "mode": norm_mode,
                "players_affected": t_affected,
                "injuries_cleared": t_inj_cleared,
                "suspensions_cleared": t_sus_cleared,
            }
        )

    if not dry_run:
        await db.commit()

    return {
        "dry_run": bool(dry_run),
        "mode": norm_mode,
        "teams_updated": len(unique_ids),
        "players_changed": len(changes),
        "injuries_cleared": total_inj_cleared,
        "suspensions_cleared": total_sus_cleared,
        "blocked_team_ids": [],
        "team_results": team_results,
        "changes": changes,
    }


INFIRMARY_MIN_REMAINING = 2


async def get_infirmary_overview(db: AsyncSession) -> dict[str, Any]:
    """List all currently injured players across clubs with Enfermería decrement caps."""
    state = await _collect_updtr_state(db)
    team_info_map: dict[str, dict[str, Any]] = state["team_info_map"]
    players_by_team: dict[str, list[Player]] = state["players_by_team"]

    injured_rows: list[dict[str, Any]] = []
    for tid, info in team_info_map.items():
        latest_mid = info.get("last_match_id")
        for p in players_by_team.get(tid, []):
            inj_now = int(p.inj)
            if inj_now <= 0:
                continue
            meta = p.legacy_meta_json if isinstance(p.legacy_meta_json, dict) else None
            pos = infer_player_position_esms(
                name=p.name,
                st=p.st,
                tk=p.tk,
                ps=p.ps,
                sh=p.sh,
                meta=meta,
            )
            pending_skip = bool(
                latest_mid and (meta or {}).get("updtr_skip_inj_match_id") == latest_mid
            )
            injured_rows.append(
                {
                    "player_id": p.id,
                    "player_name": p.name,
                    "position_esms": pos,
                    "age": int(p.age),
                    "team_id": tid,
                    "team_abbr": info["abbr"],
                    "team_full_name": info["full_name"],
                    "league_id": info["league_id"],
                    "league_name": info["league_name"],
                    "crest_url": info["crest_url"],
                    "fit": int(p.fit),
                    "inj": inj_now,
                    "sus": int(p.sus),
                    "min_remaining": INFIRMARY_MIN_REMAINING,
                    "max_decrement": max(0, inj_now - INFIRMARY_MIN_REMAINING),
                    "pending_updtr_skip": pending_skip,
                }
            )

    injured_rows.sort(
        key=lambda r: (
            -r["inj"],
            r["team_abbr"].casefold(),
            r["player_name"].casefold(),
            r["player_id"],
        )
    )
    return {
        "min_remaining": INFIRMARY_MIN_REMAINING,
        "players": injured_rows,
    }


async def apply_infirmary(
    db: AsyncSession,
    *,
    adjustments: list[dict[str, Any]],
) -> dict[str, Any]:
    """Decrement injury matchdays for injured players while preserving the mandatory minimum (2)."""
    if not adjustments:
        raise MatchApplicationError("Debes seleccionar al menos un jugador lesionado.")

    req_by_pid: dict[str, int] = {}
    for item in adjustments:
        pid = str(item["player_id"])
        dec = int(item["decrement"])
        if pid in req_by_pid:
            raise MatchApplicationError("Jugador duplicado en la solicitud de enfermería.")
        if dec < 1:
            raise MatchApplicationError("El descuento en enfermería debe ser de al menos 1 jornada.")
        req_by_pid[pid] = dec

    target_ids = sorted(req_by_pid.keys())
    players = (
        await db.execute(
            select(Player).where(Player.id.in_(target_ids)).order_by(Player.id).with_for_update()
        )
    ).scalars().all()
    p_map = {p.id: p for p in players}
    missing = [pid for pid in target_ids if pid not in p_map]
    if missing:
        raise MatchApplicationError(f"Jugador(es) no encontrado(s): {', '.join(missing)}.")

    team_ids = sorted({p.team_id for p in players})
    teams = (await db.execute(select(Team).where(Team.id.in_(team_ids)))).scalars().all()
    team_map = {t.id: t for t in teams}

    changes: list[dict[str, Any]] = []
    total_dec = 0
    for item in adjustments:
        pid = str(item["player_id"])
        dec = req_by_pid[pid]
        p = p_map[pid]
        inj_before = int(p.inj)
        if inj_before <= 0:
            raise MatchApplicationError(f"{p.name} no está lesionado actualmente.")
        if inj_before <= INFIRMARY_MIN_REMAINING:
            raise MatchApplicationError(
                f"{p.name} tiene {inj_before} jornada(s) de lesión y siempre debe cumplir un mínimo de {INFIRMARY_MIN_REMAINING}."
            )
        inj_after = inj_before - dec
        if inj_after < INFIRMARY_MIN_REMAINING:
            raise MatchApplicationError(
                f"{p.name}: no se pueden descontar {dec} jornada(s) porque quedaría en {inj_after} y debe cumplir un mínimo de {INFIRMARY_MIN_REMAINING} jornada(s)."
            )
        p.inj = inj_after
        t_obj = team_map.get(p.team_id)
        changes.append(
            {
                "player_id": p.id,
                "player_name": p.name,
                "team_id": p.team_id,
                "team_abbr": t_obj.abbr if t_obj else "",
                "inj_before": inj_before,
                "inj_after": inj_after,
                "decrement": dec,
            }
        )
        total_dec += dec

    await db.commit()
    return {
        "min_remaining": INFIRMARY_MIN_REMAINING,
        "players_updated": len(changes),
        "total_decremented": total_dec,
        "changes": changes,
    }


async def ensure_and_verify_match_integrity(
    db: AsyncSession,
    match: Match,
    events: list[MatchEventRow],
    *,
    persist_backfill: bool = False,
) -> dict[str, Any]:
    """Ensure a played match has an integrity certificate and verify its cryptographic seal."""
    if match.status not in ("SIMULATED", "APPLIED"):
        return {
            "verified": False,
            "status_label": "PARTIDO PENDIENTE DE SIMULACION",
            "integrity_seal": None,
            "prev_seal": None,
            "simulation_seq": 0,
            "generation_count": 0,
            "blocked_resim_attempts": 0,
            "seed": match.seed,
            "canonical_seed": None,
            "seed_mode": "PENDING",
            "is_canonical_seed": False,
            "events_digest_match": False,
            "seal_signature_match": False,
            "lineup_commitment_hash": None,
            "roster_pre_match_hash": None,
            "events_digest": None,
            "sealed_at_utc": None,
        }

    live_events_digest = compute_events_digest(
        events,
        match.home_score,
        match.away_score,
        match.pen_home,
        match.pen_away,
    )
    meta = dict(match.stats_summary_json) if isinstance(match.stats_summary_json, dict) else {}
    had_integrity_block = isinstance(meta.get("integrity"), dict) and bool(meta.get("integrity"))
    integ = dict(meta.get("integrity")) if isinstance(meta.get("integrity"), dict) else {}
    seal_stripped = bool(had_integrity_block and not integ.get("integrity_seal"))

    if not integ.get("integrity_seal") and not seal_stripped:
        # Backfill seal deterministically only for legacy matches lacking an integrity block
        applied_rows = list(
            (
                await db.execute(
                    select(Match)
                    .where(
                        Match.competition_id == match.competition_id,
                        Match.status.in_(("SIMULATED", "APPLIED")),
                    )
                    .order_by(Match.round_number, Match.id)
                )
            )
            .scalars()
            .all()
        )
        prev_seal = GENESIS_SEAL
        for idx, m_row in enumerate(applied_rows, start=1):
            m_meta = (
                dict(m_row.stats_summary_json)
                if isinstance(m_row.stats_summary_json, dict)
                else {}
            )
            m_integ = (
                dict(m_meta.get("integrity"))
                if isinstance(m_meta.get("integrity"), dict)
                else {}
            )
            if m_integ.get("integrity_seal"):
                prev_seal = str(m_integ["integrity_seal"])
                continue
            m_events = (
                events
                if m_row.id == match.id
                else list(
                    (
                        await db.execute(
                            select(MatchEventRow)
                            .where(MatchEventRow.match_id == m_row.id)
                            .order_by(MatchEventRow.seq)
                        )
                    )
                    .scalars()
                    .all()
                )
            )
            m_ev_digest = compute_events_digest(
                m_events,
                m_row.home_score,
                m_row.away_score,
                m_row.pen_home,
                m_row.pen_away,
            )
            l_hash = hashlib.sha256(
                f"LINEUP|{m_row.id}|{m_row.home_team_id}|{m_row.away_team_id}".encode()
            ).hexdigest()[:24]
            r_hash = hashlib.sha256(
                f"ROSTER|{m_row.competition_id}|{m_row.id}|R{m_row.round_number}".encode()
            ).hexdigest()[:24]
            c_seed = int(m_row.seed if m_row.seed is not None else 1)
            s_mode = "CANONICAL-HMAC-SHA256"
            seal = compute_integrity_seal(
                match_id=m_row.id,
                competition_id=m_row.competition_id,
                round_number=m_row.round_number,
                home_score=m_row.home_score,
                away_score=m_row.away_score,
                seed=c_seed,
                seed_mode=s_mode,
                simulation_seq=idx,
                prev_seal=prev_seal,
                lineup_hash=l_hash,
                roster_hash=r_hash,
                events_digest=m_ev_digest,
            )
            sealed_dt = m_row.applied_at or datetime.now(UTC)
            new_integ = {
                "version": "ESMS-SEC-1.0",
                "integrity_seal": seal,
                "prev_seal": prev_seal,
                "simulation_seq": idx,
                "generation_count": 1,
                "blocked_resim_attempts": 0,
                "seed": c_seed,
                "canonical_seed": c_seed,
                "seed_mode": s_mode,
                "is_canonical_seed": True,
                "lineup_commitment_hash": l_hash,
                "roster_pre_match_hash": r_hash,
                "events_digest": m_ev_digest,
                "sealed_at_utc": sealed_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            if persist_backfill:
                m_meta["integrity"] = new_integ
                m_row.stats_summary_json = m_meta
            prev_seal = seal
            if m_row.id == match.id:
                integ = new_integ
        if persist_backfill:
            await db.commit()

    stored_seal = str(integ.get("integrity_seal") or "")
    stored_ev_digest = str(integ.get("events_digest") or "")
    raw_seed = integ.get("seed")
    if raw_seed is not None:
        seed_val = int(raw_seed)
    elif match.seed is not None:
        seed_val = int(match.seed)
    else:
        seed_val = 1
    seed_mode = str(integ.get("seed_mode") or "CANONICAL-HMAC-SHA256")
    sim_seq = int(integ.get("simulation_seq") or 1)
    prev_seal_val = str(integ.get("prev_seal") or GENESIS_SEAL)
    l_hash_val = str(integ.get("lineup_commitment_hash") or "")
    r_hash_val = str(integ.get("roster_pre_match_hash") or "")

    expected_seal = compute_integrity_seal(
        match_id=match.id,
        competition_id=match.competition_id,
        round_number=match.round_number,
        home_score=match.home_score,
        away_score=match.away_score,
        seed=seed_val,
        seed_mode=seed_mode,
        simulation_seq=sim_seq,
        prev_seal=prev_seal_val,
        lineup_hash=l_hash_val,
        roster_hash=r_hash_val,
        events_digest=live_events_digest,
    )
    events_digest_match = hmac.compare_digest(live_events_digest, stored_ev_digest)
    seal_signature_match = bool(stored_seal) and hmac.compare_digest(expected_seal, stored_seal)
    seed_column_match = (
        raw_seed is None
        or match.seed is None
        or int(raw_seed) == int(match.seed)
    )
    chain_prev_match = True
    if sim_seq > 1:
        comp_matches = (
            await db.execute(
                select(Match).where(
                    Match.competition_id == match.competition_id,
                    Match.status.in_(("SIMULATED", "APPLIED")),
                )
            )
        ).scalars().all()
        for cm in comp_matches:
            cm_meta = cm.stats_summary_json if isinstance(cm.stats_summary_json, dict) else {}
            cm_integ = cm_meta.get("integrity") if isinstance(cm_meta.get("integrity"), dict) else {}
            if int(cm_integ.get("simulation_seq", 0)) == sim_seq - 1:
                prev_actual = str(cm_integ.get("integrity_seal") or "")
                if prev_actual and not hmac.compare_digest(prev_seal_val, prev_actual):
                    chain_prev_match = False
                break

    gen_count = int(integ.get("generation_count", 1))
    blocked_attempts = int(integ.get("blocked_resim_attempts", 0))
    verified = bool(
        not seal_stripped
        and events_digest_match
        and seal_signature_match
        and seed_column_match
        and chain_prev_match
        and gen_count == 1
    )

    if verified:
        if seed_mode == "CANONICAL-HMAC-SHA256":
            status_label = "CERTIFICADO OFICIAL VERIFICADO - SIMULACION UNICA E INMUTABLE"
        else:
            status_label = "CERTIFICADO VERIFICADO - SIMULACION UNICA (SEMILLA DE PRUEBA)"
    else:
        status_label = "ALERTA DE INTEGRIDAD - SELLO O CRONICA ALTERADOS"

    raw_canon_seed = integ.get("canonical_seed")
    canon_seed_val = int(raw_canon_seed) if raw_canon_seed is not None else seed_val

    return {
        "verified": verified,
        "status_label": status_label,
        "integrity_seal": stored_seal,
        "prev_seal": prev_seal_val,
        "simulation_seq": sim_seq,
        "generation_count": gen_count,
        "blocked_resim_attempts": blocked_attempts,
        "seed": seed_val,
        "canonical_seed": canon_seed_val,
        "seed_mode": seed_mode,
        "is_canonical_seed": bool(integ.get("is_canonical_seed", True)),
        "events_digest_match": events_digest_match,
        "seal_signature_match": seal_signature_match,
        "lineup_commitment_hash": l_hash_val,
        "roster_pre_match_hash": r_hash_val,
        "events_digest": live_events_digest,
        "sealed_at_utc": str(integ.get("sealed_at_utc") or ""),
    }
