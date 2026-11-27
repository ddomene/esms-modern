"""League Rerater (age + position trainer with frequency lock) and Season Finalization service."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from esms_api.db.orm_models import Competition, League, Match, Player, Season, Team
from esms_api.services.match_application_service import (
    MatchApplicationError,
    _as_utc,
    orm_player_to_engine,
    rules_from_json,
)
from esms_api.services.transfermarkt_service import infer_player_position_esms
from esms_engine import (
    RERATER_ROLE_KEYS,
    CompetitionRules,
    Position,
    apply_player_rerater_step,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

_FREQ_LABELS: dict[str, str] = {
    "PER_ROUND": "Por jornada",
    "WEEKLY": "Semanal",
    "MONTHLY": "Mensual",
    "PER_SEASON": "Una vez por temporada",
}


async def _find_latest_completed_round(
    db: AsyncSession,
    league: League,
    season_started_at: datetime | None,
) -> int | None:
    """Return the highest completed round number for the league in the active season cycle."""
    seasons = (
        await db.execute(select(Season).where(Season.league_id == league.id))
    ).scalars().all()
    if not seasons:
        return None
    season_ids = [s.id for s in seasons if s.status == "ACTIVE"] or [s.id for s in seasons]
    comp_ids = (
        await db.execute(select(Competition.id).where(Competition.season_id.in_(season_ids)))
    ).scalars().all()
    if not comp_ids:
        return None

    rows = (
        await db.execute(
            select(Match.competition_id, Match.round_number, Match.status, Match.applied_at).where(
                Match.competition_id.in_(comp_ids)
            )
        )
    ).all()

    started_utc = _as_utc(season_started_at)
    stats_by_comp_round: dict[tuple[str, int], dict[str, int]] = {}
    for comp_id, round_no, status, applied_at in rows:
        bucket = stats_by_comp_round.setdefault(
            (str(comp_id), int(round_no)), {"applied": 0, "pending": 0}
        )
        if status == "APPLIED":
            m_at = _as_utc(applied_at)
            if started_utc is None or (m_at is not None and m_at > started_utc):
                bucket["applied"] += 1
        else:
            bucket["pending"] += 1

    completed = [
        rnd
        for (_cid, rnd), counts in stats_by_comp_round.items()
        if counts["applied"] > 0 and counts["pending"] == 0
    ]
    return max(completed) if completed else None


async def evaluate_league_rerater_status(
    db: AsyncSession,
    league: League,
    rules: CompetitionRules,
    *,
    teams_count: int,
    players_count: int,
    reference_now: datetime | None = None,
) -> dict[str, Any]:
    """Compute Rerater frequency registration, period key, and lock state for a league."""
    rer_cfg = rules.rerater_config
    freq = rer_cfg.frequency
    cycle = int(league.rerater_season_cycle or 1)
    now_utc = _as_utc(reference_now) or datetime.now(UTC)

    brackets_payload = [
        {
            "label": b.label,
            "min_age": int(b.min_age),
            "max_age": int(b.max_age) if b.max_age is not None else None,
            "deltas": {k: int(b.deltas.get(k, 0)) for k in RERATER_ROLE_KEYS},
        }
        for b in rer_cfg.brackets
    ]

    last_at = _as_utc(league.rerater_last_at)
    base: dict[str, Any] = {
        "league_id": league.id,
        "league_name": league.name,
        "season_cycle": cycle,
        "teams_count": teams_count,
        "players_count": players_count,
        "frequency": freq,
        "frequency_registered": freq is not None,
        "current_period_key": None,
        "current_period_label": None,
        "is_locked": True,
        "lock_reason": None,
        "next_unlock_at": None,
        "rerater_last_at": last_at,
        "rerater_last_period_key": league.rerater_last_period_key,
        "rerater_last_label": league.rerater_last_label,
        "brackets": brackets_payload,
    }

    if freq is None:
        base["lock_reason"] = (
            "Frecuencia sin registrar: configura en Configuraciones → Rerater si esta liga usa "
            "Por jornada, Semanal, Mensual o Una vez por temporada."
        )
        return base

    if freq == "PER_ROUND":
        latest_rnd = await _find_latest_completed_round(
            db, league, league.rerater_season_started_at
        )
        if latest_rnd is None:
            base["lock_reason"] = (
                f"Bloqueado: simula primero una jornada completa en la Temporada {cycle} "
                "para habilitar el Rerater por jornada."
            )
            return base
        period_key = f"round:c{cycle}:r{latest_rnd}"
        period_label = f"T{cycle} · Jornada {latest_rnd}"
        is_locked = league.rerater_last_period_key == period_key
        base["current_period_key"] = period_key
        base["current_period_label"] = period_label
        base["is_locked"] = is_locked
        if is_locked:
            base["lock_reason"] = (
                f"Bloqueado: ya ejecutado para {period_label}. "
                f"Se desbloqueará cuando finalice la Jornada {latest_rnd + 1}."
            )
        return base

    if freq == "WEEKLY":
        iso_year, iso_week, _ = now_utc.isocalendar()
        period_key = f"week:{iso_year}-W{iso_week:02d}"
        period_label = f"Semana {iso_year}-W{iso_week:02d}"
        monday_this_week = (now_utc - timedelta(days=now_utc.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        next_unlock = monday_this_week + timedelta(days=7)
        is_locked = league.rerater_last_period_key == period_key
        base["current_period_key"] = period_key
        base["current_period_label"] = period_label
        base["is_locked"] = is_locked
        base["next_unlock_at"] = next_unlock
        if is_locked:
            base["lock_reason"] = (
                f"Bloqueado: ya ejecutado en {period_label} ({_FREQ_LABELS[freq]}). "
                f"Próximo desbloqueo el {next_unlock.strftime('%d/%m/%Y')}."
            )
        return base

    if freq == "MONTHLY":
        period_key = f"month:{now_utc.year:04d}-{now_utc.month:02d}"
        period_label = f"Mes {now_utc.year:04d}-{now_utc.month:02d}"
        if now_utc.month == 12:
            next_unlock = datetime(now_utc.year + 1, 1, 1, tzinfo=UTC)
        else:
            next_unlock = datetime(now_utc.year, now_utc.month + 1, 1, tzinfo=UTC)
        is_locked = league.rerater_last_period_key == period_key
        base["current_period_key"] = period_key
        base["current_period_label"] = period_label
        base["is_locked"] = is_locked
        base["next_unlock_at"] = next_unlock
        if is_locked:
            base["lock_reason"] = (
                f"Bloqueado: ya ejecutado en {period_label} ({_FREQ_LABELS[freq]}). "
                f"Próximo desbloqueo el {next_unlock.strftime('%d/%m/%Y')}."
            )
        return base

    # PER_SEASON
    period_key = f"season:{cycle}"
    period_label = f"Temporada {cycle}"
    is_locked = league.rerater_last_period_key == period_key
    base["current_period_key"] = period_key
    base["current_period_label"] = period_label
    base["is_locked"] = is_locked
    if is_locked:
        base["lock_reason"] = (
            f"Bloqueado: ya ejecutado en la {period_label} (Una vez por temporada). "
            "Se desbloqueará tras ejecutar 'Finalizar Temporada'."
        )
    return base


async def get_rerater_overview(
    db: AsyncSession, *, reference_now: datetime | None = None
) -> dict[str, Any]:
    """Return all domestic leagues with their Rerater cadence and frequency-lock status."""
    leagues = (await db.execute(select(League).order_by(League.name))).scalars().all()
    teams = (await db.execute(select(Team))).scalars().all()
    players = (await db.execute(select(Player.id, Player.team_id))).all()

    team_counts: dict[str, int] = {}
    team_league: dict[str, str] = {}
    for t in teams:
        team_counts[t.league_id] = team_counts.get(t.league_id, 0) + 1
        team_league[t.id] = t.league_id

    player_counts: dict[str, int] = {}
    for _pid, tid in players:
        lid = team_league.get(tid)
        if lid:
            player_counts[lid] = player_counts.get(lid, 0) + 1

    rows: list[dict[str, Any]] = []
    for lg in leagues:
        rjson = lg.rules_json if isinstance(lg.rules_json, dict) else {}
        t_cnt = team_counts.get(lg.id, 0)
        # Domestic leagues own clubs; Cups borrow clubs from domestic leagues.
        if str(rjson.get("competition_type") or "").upper() == "CUP" and t_cnt == 0:
            continue
        rules = rules_from_json(rjson)
        status = await evaluate_league_rerater_status(
            db,
            lg,
            rules,
            teams_count=t_cnt,
            players_count=player_counts.get(lg.id, 0),
            reference_now=reference_now,
        )
        rows.append(status)
    return {"leagues": rows}


async def apply_league_rerater(
    db: AsyncSession,
    *,
    league_id: str,
    dry_run: bool = False,
    reference_now: datetime | None = None,
) -> dict[str, Any]:
    """Preview or apply age + position Rerater to all players in a domestic league."""
    league_stmt = select(League).where(League.id == league_id)
    if not dry_run:
        league_stmt = league_stmt.with_for_update()
    league = (await db.execute(league_stmt)).scalar_one_or_none()
    if league is None:
        raise MatchApplicationError("Liga no encontrada.")

    team_stmt = select(Team).where(Team.league_id == league.id).order_by(Team.id)
    if not dry_run:
        team_stmt = team_stmt.with_for_update()
    teams = sorted((await db.execute(team_stmt)).scalars().all(), key=lambda t: t.abbr)
    team_map = {t.id: t for t in teams}
    team_ids = list(team_map.keys())
    if team_ids:
        player_stmt = (
            select(Player)
            .where(Player.team_id.in_(team_ids))
            .order_by(Player.team_id, Player.id)
        )
        if not dry_run:
            player_stmt = player_stmt.with_for_update()
        players = sorted(
            (await db.execute(player_stmt)).scalars().all(),
            key=lambda p: (p.team_id, p.name),
        )
    else:
        players = []

    rules_dict = league.rules_json if isinstance(league.rules_json, dict) else {}
    if str(rules_dict.get("competition_type") or "").upper() == "CUP" and not teams:
        raise MatchApplicationError(
            "El Rerater solo está disponible para ligas con equipos propios."
        )
    rules = rules_from_json(rules_dict)
    status = await evaluate_league_rerater_status(
        db,
        league,
        rules,
        teams_count=len(teams),
        players_count=len(players),
        reference_now=reference_now,
    )

    if not status["frequency_registered"]:
        raise MatchApplicationError(
            status["lock_reason"]
            or "Debes registrar previamente la frecuencia del Rerater en Configuraciones."
        )
    if not dry_run and status["is_locked"]:
        raise MatchApplicationError(
            status["lock_reason"]
            or "El Rerater está bloqueado hasta el próximo periodo."
        )

    period_key = str(status["current_period_key"] or "preview")
    period_label = str(status["current_period_label"] or _FREQ_LABELS[str(status["frequency"])])
    rer_cfg = rules.rerater_config
    ab_cfg = rules.ab_config

    changes: list[dict[str, Any]] = []
    skill_upgrades = 0
    skill_downgrades = 0
    now_utc = _as_utc(reference_now) or datetime.now(UTC)

    for p in players:
        t = team_map[p.team_id]
        meta = p.legacy_meta_json if isinstance(p.legacy_meta_json, dict) else None
        pos_code = infer_player_position_esms(
            name=p.name,
            st=p.st,
            tk=p.tk,
            ps=p.ps,
            sh=p.sh,
            meta=meta,
        )
        pos_enum = Position(pos_code)
        res = apply_player_rerater_step(
            orm_player_to_engine(p),
            pos_enum,
            rer_cfg,
            ab_cfg,
        )
        delta = int(res["ab_delta"])
        sk_before = int(res["skill_before"])
        sk_after = int(res["skill_after"])
        ab_before = int(res["ab_before"])
        ab_after = int(res["ab_after"])
        if sk_after > sk_before:
            skill_upgrades += 1
        elif sk_after < sk_before:
            skill_downgrades += 1

        if delta != 0 or sk_after != sk_before or ab_after != ab_before:
            changes.append(
                {
                    "player_id": p.id,
                    "player_name": p.name,
                    "team_id": t.id,
                    "team_abbr": t.abbr,
                    "age": int(p.age),
                    "role": str(res["role"]),
                    "bracket_label": res["bracket_label"],
                    "skill_key": str(res["skill_key"]),
                    "ab_delta": delta,
                    "skill_before": sk_before,
                    "skill_after": sk_after,
                    "ab_before": ab_before,
                    "ab_after": ab_after,
                }
            )
            if not dry_run:
                p.st = int(res["st"])
                p.tk = int(res["tk"])
                p.ps = int(res["ps"])
                p.sh = int(res["sh"])
                p.st_ab = int(res["st_ab"])
                p.tk_ab = int(res["tk_ab"])
                p.ps_ab = int(res["ps_ab"])
                p.sh_ab = int(res["sh_ab"])

    if not dry_run:
        league.rerater_last_at = now_utc
        league.rerater_last_period_key = period_key
        league.rerater_last_label = f"{period_label} ({_FREQ_LABELS[str(status['frequency'])]})"
        await db.commit()

    return {
        "dry_run": bool(dry_run),
        "league_id": league.id,
        "league_name": league.name,
        "frequency": str(status["frequency"]),
        "period_key": period_key,
        "period_label": period_label,
        "teams_updated": len(teams),
        "players_evaluated": len(players),
        "players_changed": len(changes),
        "skill_upgrades": skill_upgrades,
        "skill_downgrades": skill_downgrades,
        "changes": changes,
    }


async def finalize_league_season(
    db: AsyncSession,
    *,
    league_id: str,
    increment_age: bool,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Reset all season player stats to 0, fit to 100, optionally age +1, and unlock next season."""
    league_stmt = select(League).where(League.id == league_id)
    if not dry_run:
        league_stmt = league_stmt.with_for_update()
    league = (await db.execute(league_stmt)).scalar_one_or_none()
    if league is None:
        raise MatchApplicationError("Liga no encontrada.")

    team_stmt = select(Team).where(Team.league_id == league.id).order_by(Team.id)
    if not dry_run:
        team_stmt = team_stmt.with_for_update()
    teams = sorted((await db.execute(team_stmt)).scalars().all(), key=lambda t: t.abbr)
    raw_rules = league.rules_json if isinstance(league.rules_json, dict) else {}
    if not teams and str(raw_rules.get("competition_type") or "").upper() == "CUP":
        raise MatchApplicationError(
            f"La competición '{league.name}' es una Copa sin equipos domésticos propios."
        )
    team_ids = [t.id for t in teams]
    if team_ids:
        player_stmt = (
            select(Player)
            .where(Player.team_id.in_(team_ids))
            .order_by(Player.team_id, Player.id)
        )
        if not dry_run:
            player_stmt = player_stmt.with_for_update()
        players = sorted(
            (await db.execute(player_stmt)).scalars().all(),
            key=lambda p: (p.team_id, p.name),
        )
    else:
        players = []

    cycle_before = int(league.rerater_season_cycle or 1)
    cycle_after = cycle_before + 1
    players_with_stats = 0
    players_fatigued = 0
    injuries_cleared = 0
    suspensions_cleared = 0
    dp_cleared = 0

    for p in players:
        has_stats = (
            any(
                int(v) != 0
                for v in (
                    p.gam,
                    p.sub,
                    p.min_played,
                    p.mom,
                    p.sav,
                    p.con,
                    p.ktk,
                    p.kps,
                    p.sht,
                    p.sot,
                    p.gls,
                    p.ass,
                )
            )
            or float(p.rat_avg) != 0.0
        )
        if has_stats:
            players_with_stats += 1
        if int(p.fit) < 100:
            players_fatigued += 1
        if int(p.inj) > 0:
            injuries_cleared += 1
        if int(p.sus) > 0:
            suspensions_cleared += 1
        if int(p.dp) > 0:
            dp_cleared += 1

        if not dry_run:
            p.gam = 0
            p.sub = 0
            p.min_played = 0
            p.mom = 0
            p.rat_avg = 0.0
            p.sav = 0
            p.con = 0
            p.ktk = 0
            p.kps = 0
            p.sht = 0
            p.sot = 0
            p.gls = 0
            p.ass = 0
            p.dp = 0
            p.inj = 0
            p.sus = 0
            p.fit = 100
            if isinstance(p.legacy_meta_json, dict) and (
                "updtr_skip_sus_match_id" in p.legacy_meta_json
                or "updtr_skip_inj_match_id" in p.legacy_meta_json
            ):
                cleaned_meta = dict(p.legacy_meta_json)
                cleaned_meta.pop("updtr_skip_sus_match_id", None)
                cleaned_meta.pop("updtr_skip_inj_match_id", None)
                p.legacy_meta_json = cleaned_meta
            if increment_age:
                p.age = int(p.age) + 1

    if not dry_run:
        now = datetime.now(UTC)
        league.rerater_season_cycle = cycle_after
        league.rerater_season_started_at = now
        for t in teams:
            t.last_updtr_label = f"Fin Temporada {cycle_before}"
            t.last_updtr_mode = "FULL"
            t.last_updtr_at = now
            t.last_full_updtr_at = now
        await db.commit()

    return {
        "dry_run": bool(dry_run),
        "league_id": league.id,
        "league_name": league.name,
        "increment_age": bool(increment_age),
        "season_cycle_before": cycle_before,
        "season_cycle_after": cycle_after,
        "teams_reset": len(teams),
        "players_reset": len(players),
        "players_with_stats": players_with_stats,
        "players_fatigued": players_fatigued,
        "injuries_cleared": injuries_cleared,
        "suspensions_cleared": suspensions_cleared,
        "dp_cleared": dp_cleared,
    }
