"""Lineup submission, formation/order validation, and RBAC secrecy protection."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from esms_api.auth.security import get_current_user, require_manager_or_admin
from esms_api.db.orm_models import (
    Competition,
    League,
    Lineup,
    Match,
    Player,
    Season,
    TacticSet,
    Team,
    User,
)
from esms_api.db.session import get_db
from esms_api.schemas import LineupSubmitRequest
from esms_api.services.match_application_service import (
    deserialize_tactics_matrix,
    orm_player_to_engine,
    rules_from_json,
)
from esms_engine import (
    LineupSlot,
    MatchInput,
    OrderParseError,
    Position,
    TeamInput,
    default_tactics_matrix_for_mode,
    extract_team_aggression_from_orders,
    parse_team_orders,
    validate_orders_allowed_positions,
    validate_team_lineup,
)
from esms_engine.models import PlayerMatchState
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/matches", tags=["lineups"])


def _dummy_slots_for_order_check(
    team_input: TeamInput, players: dict[str, Any]
) -> dict[int, PlayerMatchState]:
    slots: dict[int, PlayerMatchState] = {}
    idx = 1
    for is_starter, lst in ((True, team_input.starters), (False, team_input.bench)):
        for slot in lst:
            p_in = players.get(slot.player_id)
            if p_in is None:
                continue
            slots[idx] = PlayerMatchState(
                player_id=slot.player_id,
                team_index=0,
                info=p_in,
                original_pos=slot.position,
                current_pos=slot.position,
                active_state="ON_PITCH" if is_starter else "BENCH",
                is_gk=is_starter and slot.position == Position.GK,
                started=is_starter,
            )
            idx += 1
    return slots


@router.put("/{match_id}/lineup/{team_id}")
async def submit_lineup(
    match_id: str,
    team_id: str,
    payload: LineupSubmitRequest,
    user: User = Depends(require_manager_or_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    team = (await db.execute(select(Team).where(Team.id == team_id))).scalar_one_or_none()
    if team is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado.")
    if user.role != "ADMIN" and team.manager_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permiso para enviar la alineación de este equipo.",
        )

    match = (
        await db.execute(select(Match).where(Match.id == match_id).with_for_update())
    ).scalar_one_or_none()
    if match is None:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")
    if team_id not in (match.home_team_id, match.away_team_id):
        raise HTTPException(status_code=400, detail="El equipo no participa en este partido.")
    if match.status in ("QUEUED", "SIMULATING", "SIMULATED", "APPLIED"):
        raise HTTPException(
            status_code=409,
            detail="El partido ya fue simulado, está en cola o en ejecución.",
        )

    comp = (await db.execute(select(Competition).where(Competition.id == match.competition_id))).scalar_one()
    season = (await db.execute(select(Season).where(Season.id == comp.season_id))).scalar_one()
    league = (await db.execute(select(League).where(League.id == season.league_id))).scalar_one()
    rules = rules_from_json(league.rules_json, comp.extra_time_enabled, comp.penalties_enabled)
    tactics = default_tactics_matrix_for_mode(rules.engine_mode)
    if league.tactic_set_id:
        ts = (
            await db.execute(select(TacticSet).where(TacticSet.id == league.tactic_set_id))
        ).scalar_one_or_none()
        if ts is not None:
            tactics = deserialize_tactics_matrix(ts.tactics_json, engine_mode=rules.engine_mode)

    db_players = (await db.execute(select(Player).where(Player.team_id == team_id))).scalars().all()
    engine_players = {p.id: orm_player_to_engine(p) for p in db_players}

    try:
        starters = [LineupSlot(s.player_id, Position(s.position.upper())) for s in payload.starters]
        bench = [LineupSlot(s.player_id, Position(s.position.upper())) for s in payload.subs]
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Posición inválida en alineación: {exc}") from exc

    try:
        eff_aggression, cond_orders = extract_team_aggression_from_orders(
            payload.orders, default_agg=payload.aggression
        )
    except OrderParseError as exc:
        raise HTTPException(status_code=422, detail={"errors": [str(exc)]}) from exc

    team_input = TeamInput(
        team_id=team.id,
        abbr=team.abbr,
        full_name=team.full_name,
        tactic=payload.tactic_code.upper(),
        starters=starters,
        bench=bench,
        pk_taker_id=payload.pk_taker_id,
        orders=cond_orders,
        aggression=eff_aggression,
    )
    dummy_mi = MatchInput(
        match_id=match.id,
        home=team_input,
        away=team_input,
        players=engine_players,
        rules=rules,
    )
    val_errors = validate_team_lineup(team_input, tactics, dummy_mi)
    if val_errors:
        raise HTTPException(status_code=422, detail={"errors": val_errors})

    try:
        slot_map = _dummy_slots_for_order_check(team_input, engine_players)
        rules_ast = parse_team_orders(cond_orders, tactics, slot_map)
    except OrderParseError as exc:
        raise HTTPException(status_code=422, detail={"errors": [str(exc)]}) from exc

    ast_dicts = [r.to_dict() for r in rules_ast]
    order_pos_errors = validate_orders_allowed_positions(
        ast_dicts,
        rules.formation_policy.allowed_positions,
        team_abbr=team.abbr,
    )
    if order_pos_errors:
        raise HTTPException(status_code=422, detail={"errors": order_pos_errors})
    lineup = (
        await db.execute(
            select(Lineup)
            .where(Lineup.match_id == match_id, Lineup.team_id == team_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    starters_json = [{"player_id": s.player_id, "position": s.position.value} for s in starters]
    subs_json = [{"player_id": s.player_id, "position": s.position.value} for s in bench]

    if lineup is None:
        lineup = Lineup(
            match_id=match_id,
            team_id=team_id,
            tactic_code=team_input.tactic,
            aggression=eff_aggression,
            starters_json=starters_json,
            subs_json=subs_json,
            pk_taker_id=payload.pk_taker_id,
            raw_orders_json=cond_orders,
            orders_ast_json=ast_dicts,
        )
        db.add(lineup)
    else:
        lineup.tactic_code = team_input.tactic
        lineup.aggression = eff_aggression
        lineup.starters_json = starters_json
        lineup.subs_json = subs_json
        lineup.pk_taker_id = payload.pk_taker_id
        lineup.raw_orders_json = cond_orders
        lineup.orders_ast_json = ast_dicts
        lineup.submitted_at = datetime.now(UTC)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409, detail="Conflicto al guardar la alineación; inténtalo de nuevo."
        ) from exc
    return {
        "match_id": match_id,
        "team_id": team_id,
        "tactic_code": lineup.tactic_code,
        "aggression": lineup.aggression,
        "starters": lineup.starters_json,
        "subs": lineup.subs_json,
        "pk_taker_id": lineup.pk_taker_id,
        "orders": lineup.raw_orders_json,
        "orders_ast": lineup.orders_ast_json,
        "submitted_at": lineup.submitted_at,
    }


@router.get("/{match_id}/lineup/{team_id}")
async def get_lineup(
    match_id: str,
    team_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    match = (await db.execute(select(Match).where(Match.id == match_id))).scalar_one_or_none()
    if match is None:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")
    if team_id not in (match.home_team_id, match.away_team_id):
        raise HTTPException(status_code=400, detail="El equipo no participa en este partido.")
    team = (await db.execute(select(Team).where(Team.id == team_id))).scalar_one_or_none()
    if team is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado.")

    # Pre-match opponent secrecy guard (R6)
    is_post_match = match.status in ("SIMULATED", "APPLIED")
    is_owner = team.manager_user_id == user.id
    if not is_post_match and user.role != "ADMIN" and not is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La alineación y las órdenes tácticas del rival permanecen ocultas hasta finalizar el partido.",
        )

    lineup = (
        await db.execute(select(Lineup).where(Lineup.match_id == match_id, Lineup.team_id == team_id))
    ).scalar_one_or_none()
    if lineup is None:
        return {
            "match_id": match_id,
            "team_id": team_id,
            "submitted": False,
            "tactic_code": "N",
            "aggression": 10,
            "starters": [],
            "subs": [],
            "pk_taker_id": None,
            "orders": [],
        }

    return {
        "match_id": match_id,
        "team_id": team_id,
        "submitted": True,
        "tactic_code": lineup.tactic_code,
        "aggression": int(getattr(lineup, "aggression", 10)),
        "starters": lineup.starters_json,
        "subs": lineup.subs_json,
        "pk_taker_id": lineup.pk_taker_id,
        "orders": lineup.raw_orders_json,
        "orders_ast": lineup.orders_ast_json,
        "submitted_at": lineup.submitted_at,
    }
