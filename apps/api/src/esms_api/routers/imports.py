"""Classic ESMS dry-run preview and validated commit import endpoints."""

from __future__ import annotations

import re
from dataclasses import asdict
from typing import Any

from esms_api.auth.security import require_admin
from esms_api.config import get_settings
from esms_api.db.orm_models import (
    Competition,
    League,
    Player,
    Season,
    Standing,
    TacticSet,
    Team,
    User,
)
from esms_api.db.session import get_db
from esms_api.schemas import ImportDryRunRequest, ImportRosterCommitRequest
from esms_api.services.match_application_service import (
    deserialize_tactics_matrix,
    orm_player_to_engine,
    serialize_tactics_matrix,
)
from esms_importers import (
    RosterParseError,
    TacticsParseError,
    TeamsheetParseError,
    parse_league_dat,
    parse_roster_txt,
    parse_tactics_dat,
    parse_teamsheet_txt,
)
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/imports", tags=["imports"])


def _enforce_size_limit(content: str) -> None:
    limit = get_settings().max_import_bytes
    if len(content.encode("utf-8", errors="ignore")) > limit:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"El archivo supera el límite permitido ({limit // (1024 * 1024)} MB).",
        )


@router.post("/dry-run")
async def dry_run_import(
    payload: ImportDryRunRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Parse classic ESMS artifacts safely without writing to PostgreSQL."""
    _enforce_size_limit(payload.content)

    if payload.kind == "roster":
        try:
            preview = parse_roster_txt(payload.content, id_prefix="preview")
        except RosterParseError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {
            "kind": "roster",
            "format_kind": preview.format_kind,
            "detected_columns": preview.detected_columns,
            "player_count": len(preview.players),
            "synthesized_vel": preview.synthesized_vel,
            "synthesized_sm": preview.synthesized_sm,
            "dropped_legacy_columns": preview.dropped_legacy_columns,
            "warnings": preview.warnings,
            "players_sample": [
                {
                    "name": p.name,
                    "age": p.age,
                    "nat": p.nat,
                    "st": p.st,
                    "tk": p.tk,
                    "ps": p.ps,
                    "sh": p.sh,
                    "sm": p.sm,
                    "vel": p.vel,
                    "ag": p.ag,
                    "dp": p.dp,
                    "fit": p.fit,
                }
                for p in preview.players
            ],
        }

    if payload.kind == "teamsheet":
        if not payload.team_id:
            raise HTTPException(status_code=400, detail="Se requiere team_id para previsualizar *sht.txt.")
        team_row = (
            await db.execute(select(Team).where(Team.id == payload.team_id))
        ).scalar_one_or_none()
        if team_row is None:
            raise HTTPException(status_code=404, detail="Equipo no encontrado.")
        league_row = (
            await db.execute(select(League).where(League.id == team_row.league_id))
        ).scalar_one_or_none()
        rules_dict = league_row.rules_json if (league_row and isinstance(league_row.rules_json, dict)) else {}
        engine_mode = str(rules_dict.get("engine_mode", "MODERN")).upper()
        if engine_mode not in ("LEGACY", "MODERN"):
            engine_mode = "MODERN"

        tactics_matrix = None
        if league_row is not None and league_row.tactic_set_id:
            ts = (
                await db.execute(select(TacticSet).where(TacticSet.id == league_row.tactic_set_id))
            ).scalar_one_or_none()
            if ts is not None:
                tactics_matrix = deserialize_tactics_matrix(
                    ts.tactics_json, engine_mode=engine_mode
                )

        db_players = (
            await db.execute(select(Player).where(Player.team_id == payload.team_id))
        ).scalars().all()
        if not db_players:
            raise HTTPException(status_code=404, detail="No hay jugadores registrados para ese team_id.")
        engine_players = [orm_player_to_engine(p) for p in db_players]
        try:
            ts_prev = parse_teamsheet_txt(
                payload.content,
                engine_players,
                team_id=payload.team_id,
                tactics_matrix=tactics_matrix,
                engine_mode=engine_mode,
            )
        except TeamsheetParseError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {
            "kind": "teamsheet",
            "abbr": ts_prev.team_input.abbr,
            "tactic": ts_prev.team_input.tactic,
            "aggression": ts_prev.team_input.aggression,
            "starters": [{"player_id": s.player_id, "position": s.position.value} for s in ts_prev.team_input.starters],
            "bench": [{"player_id": s.player_id, "position": s.position.value} for s in ts_prev.team_input.bench],
            "pk_taker_id": ts_prev.team_input.pk_taker_id,
            "n_to_one_mappings": ts_prev.n_to_one_mappings,
            "converted_orders": ts_prev.converted_orders,
            "orders": ts_prev.team_input.orders,
            "warnings": ts_prev.warnings,
        }

    if payload.kind == "tactics":
        try:
            matrix = parse_tactics_dat(payload.content)
        except TacticsParseError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {
            "kind": "tactics",
            "tactics": matrix.tactic_names,
            "positions_covered": 11,
            "bonuses_count": len(matrix.bonuses),
            "matrix": serialize_tactics_matrix(matrix),
        }

    # league.dat
    try:
        res = parse_league_dat(payload.content)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Archivo league.dat inválido: {exc}") from exc
    return {
        "kind": "league",
        "home_bonus": res.rules.home_bonus,
        "dp_for_yellow": res.rules.dp_for_yellow,
        "dp_for_red": res.rules.dp_for_red,
        "suspension_margin": res.rules.suspension_margin,
        "max_injury_length": res.rules.max_injury_length,
        "updtr_fitness_gain": res.rules.updtr_fitness_gain,
        "updtr_fitness_after_injury": res.rules.updtr_fitness_after_injury,
        "ab_config": asdict(res.rules.ab_config),
        "abbreviations": res.abbreviations,
        "warnings": res.warnings,
    }


@router.post("/commit-roster", status_code=status.HTTP_201_CREATED)
async def commit_roster_import(
    payload: ImportRosterCommitRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Commit parsed classic/modern roster into PostgreSQL creating or updating team."""
    _enforce_size_limit(payload.content)
    abbr = payload.team_abbr.strip().upper()
    full_name = payload.team_full_name.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,16}", abbr):
        raise HTTPException(
            status_code=422,
            detail="La abreviatura debe tener entre 2 y 16 caracteres alfanuméricos ('-' y '_' permitidos).",
        )
    if len(full_name) < 2:
        raise HTTPException(
            status_code=422,
            detail="El nombre completo del equipo debe tener al menos 2 caracteres.",
        )

    league = (await db.execute(select(League).where(League.id == payload.league_id))).scalar_one_or_none()
    if league is None:
        raise HTTPException(status_code=404, detail="Liga no encontrada.")

    try:
        preview = parse_roster_txt(payload.content, id_prefix=abbr.lower())
    except RosterParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    team = (
        await db.execute(
            select(Team).where(Team.league_id == league.id, func.upper(Team.abbr) == abbr)
        )
    ).scalar_one_or_none()
    if team is not None and payload.create_only:
        raise HTTPException(
            status_code=409,
            detail=f"Ya existe un equipo con abreviatura '{abbr}' en esta competición.",
        )
    if team is None:
        team = Team(league_id=league.id, abbr=abbr, full_name=full_name)
        db.add(team)
        await db.flush()

        # Attach to active competition standings if any exists without creating duplicates
        seasons = (await db.execute(select(Season).where(Season.league_id == league.id))).scalars().all()
        for season in seasons:
            comps = (await db.execute(select(Competition).where(Competition.season_id == season.id))).scalars().all()
            for comp in comps:
                existing_st = (
                    await db.execute(
                        select(Standing).where(
                            Standing.competition_id == comp.id,
                            Standing.team_id == team.id,
                        )
                    )
                ).scalar_one_or_none()
                if existing_st is None:
                    db.add(
                        Standing(
                            competition_id=comp.id,
                            team_id=team.id,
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

    existing_players = {
        p.name.casefold(): p
        for p in (await db.execute(select(Player).where(Player.team_id == team.id))).scalars().all()
    }
    created = 0
    updated = 0
    for p in preview.players:
        safe_name = p.name.strip()[:64]
        if not safe_name:
            continue
        orm_p = existing_players.get(safe_name.casefold()) or existing_players.get(p.name.casefold())
        fields = {
            "age": p.age,
            "nat": (p.nat or "esp").strip().lower()[:12] or "esp",
            "st": p.st,
            "tk": p.tk,
            "ps": p.ps,
            "sh": p.sh,
            "sm": p.sm,
            "vel": p.vel,
            "ag": p.ag,
            "st_ab": p.st_ab,
            "tk_ab": p.tk_ab,
            "ps_ab": p.ps_ab,
            "sh_ab": p.sh_ab,
            "gam": p.gam,
            "sub": p.sub,
            "min_played": p.min_played,
            "mom": p.mom,
            "rat_avg": p.rat_avg,
            "sav": p.sav,
            "con": p.con,
            "ktk": p.ktk,
            "kps": p.kps,
            "sht": p.sht,
            "sot": p.sot,
            "gls": p.gls,
            "ass": p.ass,
            "dp": p.dp,
            "inj": p.inj,
            "sus": p.sus,
            "fit": p.fit,
            "legacy_meta_json": {
                "format_kind": preview.format_kind,
                "synthesized_vel": preview.synthesized_vel,
                "synthesized_sm": preview.synthesized_sm,
            },
        }
        if orm_p is None:
            new_p = Player(team_id=team.id, name=safe_name, **fields)
            db.add(new_p)
            existing_players[safe_name.casefold()] = new_p
            created += 1
        else:
            prev_meta = (
                dict(orm_p.legacy_meta_json)
                if isinstance(orm_p.legacy_meta_json, dict)
                else {}
            )
            fields["legacy_meta_json"] = {**prev_meta, **fields["legacy_meta_json"]}
            for k, v in fields.items():
                setattr(orm_p, k, v)
            updated += 1

    await db.commit()
    return {
        "team_id": team.id,
        "league_id": team.league_id,
        "abbr": team.abbr,
        "full_name": team.full_name,
        "created": created,
        "updated": updated,
        "format_kind": preview.format_kind,
        "warnings": preview.warnings,
    }
