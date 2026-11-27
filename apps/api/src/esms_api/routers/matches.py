"""Match inspection, synchronous fallback simulation, round simulation, and ARQ queue endpoints."""

from __future__ import annotations

import io
import re
import zipfile
from typing import Any

from arq import create_pool
from arq.connections import RedisSettings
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
    Team,
    User,
)
from esms_api.db.session import get_db
from esms_api.routers.teams import render_team_roster_txt, resolve_team_crests
from esms_api.schemas import (
    FinalizeSeasonRequest,
    FinalizeSeasonResponse,
    InfirmaryApplyRequest,
    InfirmaryApplyResponse,
    InfirmaryOverviewResponse,
    MatchEventPublic,
    MatchSummaryPublic,
    ReraterApplyRequest,
    ReraterApplyResponse,
    ReraterOverviewResponse,
    SimulateMatchRequest,
    UpdtrApplyRequest,
    UpdtrApplyResponse,
    UpdtrExportRostersRequest,
    UpdtrOverviewResponse,
)
from esms_api.services.match_application_service import (
    MatchApplicationError,
    apply_infirmary,
    apply_updtr,
    ensure_and_verify_match_integrity,
    execute_and_apply_match,
    get_infirmary_overview,
    get_updtr_overview,
    plan_updtr_roster_folders,
    tick_league_round_recovery,
)
from esms_api.services.match_report_service import (
    build_match_editorial,
    compute_formation_string,
    format_esms_match_report_txt,
    pick_match_referee,
)
from esms_api.services.rerater_service import (
    apply_league_rerater,
    finalize_league_season,
    get_rerater_overview,
)
from esms_api.services.transfermarkt_service import POSITION_ROSTER_ORDER
from esms_engine import LineupValidationError, OrderParseError
from esms_engine.narrator import (
    clean_display_name,
    sanitize_commentary_text,
)
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api", tags=["matches"])

_pick_match_referee = pick_match_referee
_compute_formation_string = compute_formation_string
_format_esms_match_report_txt = format_esms_match_report_txt


async def _build_match_detail(
    match_id: str,
    db: AsyncSession,
    *,
    viewer: User | None = None,
) -> dict[str, Any]:
    match = (await db.execute(select(Match).where(Match.id == match_id))).scalar_one_or_none()
    if match is None:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")

    home = (await db.execute(select(Team).where(Team.id == match.home_team_id))).scalar_one()
    away = (await db.execute(select(Team).where(Team.id == match.away_team_id))).scalar_one()
    comp = (
        await db.execute(select(Competition).where(Competition.id == match.competition_id))
    ).scalar_one_or_none()
    season = (
        await db.execute(select(Season).where(Season.id == comp.season_id))
    ).scalar_one_or_none() if comp else None
    league_id = season.league_id if season else home.league_id
    league = (
        await db.execute(select(League).where(League.id == league_id))
    ).scalar_one_or_none()
    rules_dict = league.rules_json if (league and isinstance(league.rules_json, dict)) else {}
    meta = match.stats_summary_json if isinstance(match.stats_summary_json, dict) else {}
    engine_mode = str(meta.get("engine_mode") or rules_dict.get("engine_mode") or "MODERN").upper()
    if engine_mode not in ("LEGACY", "MODERN"):
        engine_mode = "MODERN"
    default_max_subs = int(rules_dict.get("max_subs_regular", 5)) + (
        int(rules_dict.get("extra_time_extra_sub", 1)) if meta.get("went_to_extra_time") else 0
    )
    max_subs_allowed = int(meta.get("max_subs_allowed") or default_max_subs)
    snapshots = meta.get("player_snapshots") if isinstance(meta.get("player_snapshots"), dict) else {}

    mgr_ids = [uid for uid in (home.manager_user_id, away.manager_user_id) if uid]
    users_by_id: dict[str, str] = {}
    if mgr_ids:
        u_rows = (await db.execute(select(User).where(User.id.in_(mgr_ids)))).scalars().all()
        users_by_id = {u.id: u.username for u in u_rows}

    lineup_rows = (
        await db.execute(select(Lineup).where(Lineup.match_id == match_id))
    ).scalars().all()
    tactics_by_team = {lr.team_id: lr.tactic_code for lr in lineup_rows}

    events = (
        await db.execute(
            select(MatchEventRow)
            .where(MatchEventRow.match_id == match_id)
            .order_by(MatchEventRow.seq)
        )
    ).scalars().all()

    sub_in_by_pid: dict[str, int] = {}
    sub_out_by_pid: dict[str, int] = {}
    inj_by_pid: set[str] = set()
    for ev in events:
        if ev.event_type == "SUBSTITUTION":
            if ev.primary_player_id:
                sub_in_by_pid[ev.primary_player_id] = ev.minute
            if ev.secondary_player_id:
                sub_out_by_pid[ev.secondary_player_id] = ev.minute
        elif ev.event_type == "INJURY" and ev.primary_player_id:
            inj_by_pid.add(ev.primary_player_id)

    stat_rows = (
        await db.execute(
            select(MatchPlayerStatRow).where(MatchPlayerStatRow.match_id == match_id)
        )
    ).scalars().all()
    player_ids = [r.player_id for r in stat_rows]
    players_by_id: dict[str, Player] = {}
    if player_ids:
        players = (
            await db.execute(select(Player).where(Player.id.in_(player_ids)))
        ).scalars().all()
        players_by_id = {p.id: p for p in players}

    box_home: list[dict[str, Any]] = []
    box_away: list[dict[str, Any]] = []
    for r in stat_rows:
        p_obj = players_by_id.get(r.player_id)
        snap = snapshots.get(r.player_id) if isinstance(snapshots.get(r.player_id), dict) else {}
        p_name = p_obj.name if p_obj else r.player_id
        item = {
            "player_id": r.player_id,
            "name": clean_display_name(p_name),
            "start_pos": r.start_pos,
            "end_pos": r.end_pos,
            "started": r.started,
            "subbed_in": r.subbed_in,
            "sub_in_min": sub_in_by_pid.get(r.player_id),
            "sub_out_min": sub_out_by_pid.get(r.player_id),
            "inj": 1 if r.player_id in inj_by_pid else 0,
            "st": snap.get("st", p_obj.st if p_obj else 1),
            "tk": snap.get("tk", p_obj.tk if p_obj else 1),
            "ps": snap.get("ps", p_obj.ps if p_obj else 1),
            "sh": snap.get("sh", p_obj.sh if p_obj else 1),
            "sm": snap.get("sm", p_obj.sm if p_obj else 60),
            "vel": snap.get("vel", p_obj.vel if p_obj else 12),
            "ag": snap.get("ag", p_obj.ag if p_obj else 25),
            "minutes": r.minutes,
            "rating": r.rating,
            "is_mom": r.is_mom,
            "xg": r.xg,
            "xa": r.xa,
            "sav": r.sav,
            "con": r.con,
            "ktk": r.ktk,
            "kps": r.kps,
            "sht": r.sht,
            "sot": r.sot,
            "gls": r.gls,
            "ass": r.ass,
            "yel": r.yel,
            "red": r.red,
            "dp_earned": r.dp_earned,
            "ab_deltas": r.ab_deltas_json,
            "end_fit": r.end_fit,
        }
        if r.team_id == home.id:
            box_home.append(item)
        else:
            box_away.append(item)

    def _box_sort_key(item: dict[str, Any]) -> tuple[int, int, str]:
        is_sub = 0 if item.get("started") else 1
        pos_idx = POSITION_ROSTER_ORDER.get(str(item.get("start_pos") or "MF"), 6)
        return (is_sub, pos_idx, str(item.get("name") or ""))

    box_home.sort(key=_box_sort_key)
    box_away.sort(key=_box_sort_key)

    crest_map = await resolve_team_crests(db, [home.id, away.id])

    match_pub = MatchSummaryPublic(
        id=match.id,
        competition_id=match.competition_id,
        round_number=match.round_number,
        home_team_id=match.home_team_id,
        away_team_id=match.away_team_id,
        home_abbr=home.abbr,
        away_abbr=away.abbr,
        home_name=clean_display_name(home.full_name),
        away_name=clean_display_name(away.full_name),
        status=match.status,
        seed=match.seed,
        home_score=match.home_score,
        away_score=match.away_score,
        pen_home=match.pen_home,
        pen_away=match.pen_away,
        home_crest_url=crest_map.get(home.id),
        away_crest_url=crest_map.get(away.id),
        stats_summary_json=match.stats_summary_json,
        applied_at=match.applied_at,
    )

    is_post_match = match.status in ("SIMULATED", "APPLIED")
    is_admin = viewer is not None and viewer.role == "ADMIN"
    can_see_home = is_post_match or is_admin or (viewer is not None and viewer.id == home.manager_user_id)
    can_see_away = is_post_match or is_admin or (viewer is not None and viewer.id == away.manager_user_id)

    h_tactic = tactics_by_team.get(home.id, "N") if can_see_home else "N"
    a_tactic = tactics_by_team.get(away.id, "N") if can_see_away else "N"
    h_starters = [p for p in box_home if p.get("started")]
    a_starters = [p for p in box_away if p.get("started")]
    integrity_info = await ensure_and_verify_match_integrity(
        db, match, list(events), persist_backfill=False
    )

    detail_payload: dict[str, Any] = {
        "match": match_pub,
        "integrity": integrity_info,
        "match_sheet": {
            "referee": _pick_match_referee(match_pub),
            "stadium": (home.stadium_name or "").strip() or None,
            "engine_mode": engine_mode,
            "max_subs_allowed": max_subs_allowed,
            "home_tactic": h_tactic,
            "away_tactic": a_tactic,
            "home_formation": _compute_formation_string(h_starters, h_tactic),
            "away_formation": _compute_formation_string(a_starters, a_tactic),
            "home_manager": (home.manager_name or "").strip()
            or users_by_id.get(home.manager_user_id or "", f"Mister {home.abbr}"),
            "away_manager": (away.manager_name or "").strip()
            or users_by_id.get(away.manager_user_id or "", f"Mister {away.abbr}"),
        },
        "box_score": {"home": box_home, "away": box_away},
        "events": [
            MatchEventPublic(
                seq=e.seq,
                phase=e.phase,
                minute=e.minute,
                added_minute=e.added_minute,
                event_type=e.event_type,
                team_abbr=e.team_abbr,
                primary_player_id=e.primary_player_id,
                primary_player_name=clean_display_name(e.primary_player_name) if e.primary_player_name else None,
                secondary_player_id=e.secondary_player_id,
                secondary_player_name=clean_display_name(e.secondary_player_name) if e.secondary_player_name else None,
                zone=e.zone,
                xg=e.xg,
                payload_json=e.payload_json,
                commentary=sanitize_commentary_text(e.commentary),
            )
            for e in events
        ],
    }
    comp_label = (
        league.name
        if (league is not None and league.name)
        else (comp.name if comp is not None else "Competición ESMS")
    )
    detail_payload["editorial"] = (
        build_match_editorial(detail_payload, comp_label) if is_post_match and events else None
    )
    return detail_payload


@router.get("/matches/{match_id}")
async def get_match_detail(
    match_id: str,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    return await _build_match_detail(match_id, db, viewer=user)


@router.get("/matches/{match_id}/verify-integrity")
async def verify_match_integrity_endpoint(
    match_id: str, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Cryptographically audit and verify the uniqueness and integrity seal of a simulated match."""
    match = (await db.execute(select(Match).where(Match.id == match_id))).scalar_one_or_none()
    if match is None:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")
    events = (
        await db.execute(
            select(MatchEventRow)
            .where(MatchEventRow.match_id == match_id)
            .order_by(MatchEventRow.seq)
        )
    ).scalars().all()
    return await ensure_and_verify_match_integrity(db, match, list(events), persist_backfill=False)


@router.post("/matches/{match_id}/verify-report-txt")
async def verify_match_report_txt_endpoint(
    match_id: str,
    payload: dict[str, Any] = Body(...),
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Verify whether a plain-text ESMS .txt match report is authentic, unique, and untampered."""
    submitted_txt = str(payload.get("report_txt") or "")
    if not submitted_txt.strip():
        raise HTTPException(status_code=422, detail="Debes proporcionar el contenido del reporte .txt.")
    if len(submitted_txt) > 512_000:
        raise HTTPException(
            status_code=413,
            detail="El reporte .txt excede el tamaño máximo permitido (512 KB).",
        )

    detail = await _build_match_detail(match_id, db, viewer=user)
    match_summary: MatchSummaryPublic = detail["match"]
    comp = (
        await db.execute(
            select(Competition).where(Competition.id == match_summary.competition_id)
        )
    ).scalar_one_or_none()
    comp_name = comp.name if comp else "Competicion ESMS"
    official_txt = _format_esms_match_report_txt(detail, comp_name)
    integ = detail["integrity"]
    official_seal = str(integ.get("integrity_seal") or "")

    def _norm(txt: str) -> str:
        normalized = "\n".join(line.rstrip() for line in txt.strip().splitlines())
        return re.sub(
            r"\(Intentos de re-simulacion bloqueados:\s*\d+\)",
            "(Intentos de re-simulacion bloqueados: 0)",
            normalized,
        )

    seal_present = bool(official_seal and official_seal in submitted_txt)
    exact_match = _norm(submitted_txt) == _norm(official_txt)
    verified = bool(integ.get("verified") and seal_present and exact_match)

    if verified:
        msg = (
            f"VERIFICACIÓN EXITOSA: El reporte .txt coincide al 100% carácter por carácter con el "
            f"registro oficial inmutable ({official_seal}, Simulación Única #{integ.get('simulation_seq', 1)})."
        )
    elif seal_present and not exact_match:
        msg = (
            "ALERTA DE MANIPULACIÓN: Aunque el archivo contiene el sello criptográfico, el texto, "
            "marcador o estadísticas del reporte .txt han sido editados manualmente respecto al original."
        )
    else:
        msg = (
            "REPORTE INVÁLIDO O FALSIFICADO: El sello criptográfico de unicidad no coincide con el "
            "partido oficial registrado en la plataforma."
        )

    return {
        "verified": verified,
        "seal_matches": seal_present,
        "exact_content_match": exact_match,
        "integrity_seal": official_seal,
        "simulation_seq": integ.get("simulation_seq", 1),
        "blocked_resim_attempts": integ.get("blocked_resim_attempts", 0),
        "message": msg,
    }


@router.get("/matches/{match_id}/export-report-txt")
async def export_match_report_txt(
    match_id: str,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Export classic ESMS plain-text match report (.txt)."""
    detail = await _build_match_detail(match_id, db, viewer=user)
    match_summary: MatchSummaryPublic = detail["match"]
    comp = (
        await db.execute(
            select(Competition).where(Competition.id == match_summary.competition_id)
        )
    ).scalar_one_or_none()
    comp_name = comp.name if comp else "Competicion ESMS"
    report_txt = _format_esms_match_report_txt(detail, comp_name)
    filename = (
        f"report_r{match_summary.round_number}_"
        f"{match_summary.home_abbr.lower()}_vs_{match_summary.away_abbr.lower()}.txt"
    )
    return Response(
        content=report_txt,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


async def _resolve_round_bundle_teams(
    db: AsyncSession,
    league: League | None,
    comp_id: str,
    round_matches: list[Match],
) -> list[Team]:
    """Resolve all clubs participating in the competition for updated roster exports."""
    team_ids: list[str] = []
    seen: set[str] = set()

    def _add_tid(tid: str | None) -> None:
        if isinstance(tid, str) and tid and tid not in seen:
            seen.add(tid)
            team_ids.append(tid)

    for m in round_matches:
        _add_tid(m.home_team_id)
        _add_tid(m.away_team_id)

    if league is not None:
        domestic_ids = (
            await db.execute(select(Team.id).where(Team.league_id == league.id))
        ).scalars().all()
        for tid in domestic_ids:
            _add_tid(tid)
        if isinstance(league.rules_json, dict):
            for tid in league.rules_json.get("participant_team_ids", []):
                _add_tid(tid)

    standing_ids = (
        await db.execute(select(Standing.team_id).where(Standing.competition_id == comp_id))
    ).scalars().all()
    for tid in standing_ids:
        _add_tid(tid)

    comp_match_rows = (
        await db.execute(
            select(Match.home_team_id, Match.away_team_id).where(Match.competition_id == comp_id)
        )
    ).all()
    for hid, aid in comp_match_rows:
        _add_tid(hid)
        _add_tid(aid)

    if not team_ids:
        return []
    teams = (await db.execute(select(Team).where(Team.id.in_(team_ids)))).scalars().all()
    return sorted(teams, key=lambda t: (t.abbr, t.full_name))


@router.get("/competitions/{comp_id}/rounds/{round_number}/export-zip")
async def export_round_bundle_zip(
    comp_id: str,
    round_number: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Download a ZIP archive with all round match reports (.txt) and updated club rosters (.txt)."""
    comp = (
        await db.execute(select(Competition).where(Competition.id == comp_id))
    ).scalar_one_or_none()
    if comp is None:
        raise HTTPException(status_code=404, detail="Competición no encontrada.")

    season = (
        await db.execute(select(Season).where(Season.id == comp.season_id))
    ).scalar_one_or_none()
    league = (
        await db.execute(select(League).where(League.id == season.league_id))
    ).scalar_one_or_none() if season else None

    round_matches = (
        await db.execute(
            select(Match)
            .where(Match.competition_id == comp_id, Match.round_number == round_number)
            .order_by(Match.id)
        )
    ).scalars().all()
    if not round_matches:
        raise HTTPException(status_code=404, detail=f"No hay partidos en la jornada {round_number}.")

    rules_dict = league.rules_json if (league and isinstance(league.rules_json, dict)) else {}
    use_legacy_27 = str(rules_dict.get("engine_mode", "MODERN")).upper() == "LEGACY"

    teams = await _resolve_round_bundle_teams(db, league, comp_id, list(round_matches))
    team_by_id = {t.id: t for t in teams}
    players_by_team: dict[str, list[Player]] = {t.id: [] for t in teams}
    if teams:
        all_players = (
            await db.execute(select(Player).where(Player.team_id.in_(list(team_by_id.keys()))))
        ).scalars().all()
        for pl in all_players:
            players_by_team.setdefault(pl.team_id, []).append(pl)

    buf = io.BytesIO()
    summary_lines = [
        f"ESMS MODERN - PAQUETE DE JORNADA {round_number}",
        "=" * 64,
        f"Liga / Torneo : {league.name if league else comp.name}",
        f"Competicion   : {comp.name}",
        f"Jornada       : {round_number}",
        f"Formato       : {'LEGACY (27 cols)' if use_legacy_27 else 'MODERNO (31 cols)'}",
        "",
        "PARTIDOS DE LA JORNADA",
        "-" * 64,
    ]

    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        used_report_names: set[str] = set()
        for idx, m in enumerate(round_matches, start=1):
            h_team = team_by_id.get(m.home_team_id)
            a_team = team_by_id.get(m.away_team_id)
            h_abbr = h_team.abbr if h_team else m.home_team_id[:6]
            a_abbr = a_team.abbr if a_team else m.away_team_id[:6]

            if m.status == "APPLIED":
                detail = await _build_match_detail(m.id, db)
                report_txt = _format_esms_match_report_txt(detail, comp.name)
                base_name = f"report_r{round_number}_{h_abbr.lower()}_vs_{a_abbr.lower()}"
                arc_name = f"partidos/{base_name}.txt"
                if arc_name in used_report_names:
                    arc_name = f"partidos/{base_name}_{idx}.txt"
                used_report_names.add(arc_name)
                zf.writestr(arc_name, report_txt.encode("utf-8"))
                pen_txt = (
                    f" (pen {m.pen_home}-{m.pen_away})"
                    if m.pen_home is not None and m.pen_away is not None
                    else ""
                )
                summary_lines.append(
                    f"  [JUGADO] {h_abbr} {m.home_score} - {m.away_score} {a_abbr}{pen_txt} -> {arc_name}"
                )
            else:
                summary_lines.append(
                    f"  [PENDIENTE] {h_abbr} vs {a_abbr} (Estado: {m.status})"
                )

        summary_lines.extend(["", "PLANTILLAS ACTUALIZADAS", "-" * 64])
        used_roster_names: set[str] = set()
        for t in teams:
            safe_abbr = re.sub(r"[^a-z0-9_-]+", "_", t.abbr.lower()).strip("_") or t.id[:8]
            roster_arc = f"plantillas/{safe_abbr}.txt"
            if roster_arc in used_roster_names:
                roster_arc = f"plantillas/{safe_abbr}_{t.id[:6]}.txt"
            used_roster_names.add(roster_arc)
            t_players = players_by_team.get(t.id, [])
            roster_txt = render_team_roster_txt(t_players, use_legacy_27=use_legacy_27)
            zf.writestr(roster_arc, roster_txt.encode("utf-8"))
            summary_lines.append(
                f"  {t.abbr} ({t.full_name}): {len(t_players)} jugadores -> {roster_arc}"
            )

        summary_lines.append("")
        zf.writestr(
            f"resumen_jornada_{round_number:02d}.txt",
            ("\n".join(summary_lines)).encode("utf-8"),
        )

    slug_src = (league.slug if league else comp.name) or "esms"
    safe_slug = re.sub(r"[^a-z0-9_-]+", "_", slug_src.lower()).strip("_") or "esms"
    zip_filename = f"{safe_slug}_jornada_{round_number:02d}.zip"
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{zip_filename}"'},
    )


@router.post("/matches/{match_id}/simulate-sync")
async def simulate_match_sync(
    match_id: str,
    payload: SimulateMatchRequest | None = None,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    req = payload or SimulateMatchRequest()
    try:
        match, _ = await execute_and_apply_match(
            db,
            match_id=match_id,
            seed=req.seed,
            auto_fill_missing_lineups=req.auto_fill_missing_lineups,
        )
    except (MatchApplicationError, LineupValidationError, OrderParseError) as exc:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return await _build_match_detail(match.id, db, viewer=_admin)


@router.post("/matches/{match_id}/queue")
async def queue_match_simulation(
    match_id: str,
    payload: SimulateMatchRequest | None = None,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    match = (
        await db.execute(select(Match).where(Match.id == match_id).with_for_update())
    ).scalar_one_or_none()
    if match is None:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")
    if match.applied_at is not None or match.status == "APPLIED":
        return {"match_id": match.id, "status": "APPLIED", "message": "El partido ya fue simulado."}
    if match.status in ("QUEUED", "SIMULATING"):
        raise HTTPException(
            status_code=409, detail="El partido ya está en cola o en simulación activa."
        )

    req = payload or SimulateMatchRequest()
    prev_status = match.status
    match.status = "QUEUED"
    await db.commit()

    settings = get_settings()
    pool = None
    try:
        redis_cfg = RedisSettings.from_dsn(settings.redis_url)
        redis_cfg.conn_retries = 1
        redis_cfg.conn_timeout = 1
        pool = await create_pool(redis_cfg)
        job = await pool.enqueue_job(
            "simulate_match_job",
            match_id,
            req.seed,
            req.auto_fill_missing_lineups,
            _job_id=f"sim:{match_id}",
        )
        return {"match_id": match.id, "status": "QUEUED", "job_id": job.job_id if job else None}
    except Exception as exc:
        await db.execute(
            update(Match)
            .where(Match.id == match_id, Match.status == "QUEUED", Match.applied_at.is_(None))
            .values(status=prev_status)
        )
        await db.commit()
        is_dev = settings.app_env.strip().lower() in ("development", "dev", "test", "testing")
        err_suffix = f" ({type(exc).__name__})" if is_dev else ""
        raise HTTPException(
            status_code=503,
            detail=f"Cola Redis/ARQ no disponible{err_suffix}. Usa la simulación síncrona controlada.",
        ) from exc
    finally:
        if pool is not None:
            await pool.aclose()


@router.post("/competitions/{comp_id}/rounds/{round_number}/simulate-sync")
async def simulate_round_sync(
    comp_id: str,
    round_number: int,
    tick_recovery: bool = Query(default=False),
    seed_base: int | None = Query(default=None),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    comp = (await db.execute(select(Competition).where(Competition.id == comp_id))).scalar_one_or_none()
    if comp is None:
        raise HTTPException(status_code=404, detail="Competición no encontrada.")
    season = (await db.execute(select(Season).where(Season.id == comp.season_id))).scalar_one()

    matches = (
        await db.execute(
            select(Match)
            .where(Match.competition_id == comp_id, Match.round_number == round_number)
            .order_by(Match.id)
        )
    ).scalars().all()
    if not matches:
        raise HTTPException(status_code=404, detail=f"No hay partidos en la jornada {round_number}.")

    results: list[dict[str, Any]] = []
    newly_applied = 0
    for idx, m in enumerate(matches):
        if m.status == "APPLIED" or m.applied_at is not None:
            results.append(
                {
                    "match_id": m.id,
                    "home_score": m.home_score,
                    "away_score": m.away_score,
                    "status": m.status,
                }
            )
            continue
        m_seed = (seed_base + idx) if seed_base is not None else None
        try:
            updated, sim_res = await execute_and_apply_match(
                db, m.id, seed=m_seed, auto_fill_missing_lineups=True
            )
        except (MatchApplicationError, LineupValidationError, OrderParseError) as exc:
            await db.rollback()
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if sim_res is not None:
            newly_applied += 1
        results.append(
            {
                "match_id": updated.id,
                "home_score": updated.home_score,
                "away_score": updated.away_score,
                "status": updated.status,
            }
        )

    recovery_summary = (
        await tick_league_round_recovery(db, season.league_id)
        if tick_recovery and newly_applied > 0
        else None
    )
    return {"round_number": round_number, "matches": results, "recovery": recovery_summary}


@router.post("/leagues/{league_id}/tick-recovery")
async def trigger_round_recovery(
    league_id: str,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    try:
        return await tick_league_round_recovery(db, league_id)
    except MatchApplicationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/updtr/overview", response_model=UpdtrOverviewResponse)
async def updtr_overview_endpoint(
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return global team recovery statuses and recent simulated events for centralized updtr."""
    return await get_updtr_overview(db)


@router.post("/updtr/apply", response_model=UpdtrApplyResponse)
async def updtr_apply_endpoint(
    payload: UpdtrApplyRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Preview or apply updtr (`FULL` for pending matches; `FITNESS_ONLY` for rest/fitness recovery)."""
    try:
        return await apply_updtr(
            db,
            team_ids=payload.team_ids,
            mode=payload.mode,
            dry_run=payload.dry_run,
            fitness_gain_override=payload.fitness_gain_override,
            label_override=payload.label_override,
        )
    except MatchApplicationError as exc:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/updtr/infirmary", response_model=InfirmaryOverviewResponse)
async def updtr_infirmary_overview_endpoint(
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List all currently injured players across teams for Enfermería management."""
    return await get_infirmary_overview(db)


@router.post("/updtr/infirmary/apply", response_model=InfirmaryApplyResponse)
async def updtr_infirmary_apply_endpoint(
    payload: InfirmaryApplyRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Apply Enfermería injury reductions while preserving the mandatory 2-match minimum."""
    try:
        return await apply_infirmary(
            db,
            adjustments=[
                {"player_id": item.player_id, "decrement": item.decrement}
                for item in payload.adjustments
            ],
        )
    except MatchApplicationError as exc:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/updtr/export-rosters.zip")
async def export_updtr_rosters_zip_endpoint(
    payload: UpdtrExportRostersRequest = Body(default_factory=UpdtrExportRostersRequest),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Download all team .txt rosters organized into cup/event folders and origin league folders."""
    folder_by_team, state = await plan_updtr_roster_folders(db, event_keys=payload.event_keys)
    team_obj_map: dict[str, Team] = state["team_obj_map"]
    players_by_team: dict[str, list[Player]] = state["players_by_team"]
    rules_by_league_id = state["rules_by_league_id"]

    buf = io.BytesIO()
    used_paths: set[str] = set()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        sorted_items = sorted(
            folder_by_team.items(),
            key=lambda kv: (kv[1].casefold(), team_obj_map[kv[0]].abbr.casefold(), kv[0]),
        )
        for tid, folder in sorted_items:
            team_obj = team_obj_map[tid]
            rules = rules_by_league_id.get(team_obj.league_id)
            use_legacy_27 = bool(rules and rules.engine_mode == "LEGACY")
            roster_txt = render_team_roster_txt(
                players_by_team.get(tid, []),
                use_legacy_27=use_legacy_27,
            )
            base_slug = re.sub(r'[\\/:*?"<>|]+', "_", team_obj.abbr.strip().lower()) or tid[:6]
            arc_path = f"{folder}/{base_slug}.txt"
            if arc_path.casefold() in used_paths:
                arc_path = f"{folder}/{base_slug}_{tid[:4]}.txt"
            used_paths.add(arc_path.casefold())
            zf.writestr(arc_path, roster_txt.encode("utf-8"))

    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="plantillas_updtr.zip"'},
    )


@router.get("/rerater/overview", response_model=ReraterOverviewResponse)
async def rerater_overview_endpoint(
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return domestic leagues with their Rerater cadence registration and lock status."""
    return await get_rerater_overview(db)


@router.post("/rerater/apply", response_model=ReraterApplyResponse)
async def rerater_apply_endpoint(
    payload: ReraterApplyRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Preview or apply league Rerater with strict frequency-based cooldown locking."""
    try:
        return await apply_league_rerater(
            db,
            league_id=payload.league_id,
            dry_run=payload.dry_run,
        )
    except MatchApplicationError as exc:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/season/finalize", response_model=FinalizeSeasonResponse)
async def finalize_season_endpoint(
    payload: FinalizeSeasonRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Reset player stats to 0 and Fit to 100, optionally increment age +1, and advance cycle."""
    try:
        return await finalize_league_season(
            db,
            league_id=payload.league_id,
            increment_age=payload.increment_age,
            dry_run=payload.dry_run,
        )
    except MatchApplicationError as exc:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
