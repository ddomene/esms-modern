"""Round teamsheet folder, multi-error validation, auto-fix, and 442T simulator endpoints."""

from __future__ import annotations

from typing import Any

from esms_api.auth.security import require_admin
from esms_api.db.orm_models import User
from esms_api.db.session import get_db
from esms_api.services.lineup_validator_service import (
    auto_fix_team_teamsheet,
    check_round_teamsheets,
    generate_442t_all_ko,
    generate_442t_for_team,
    open_round_folder,
    open_team_teamsheet_file,
)
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/competitions", tags=["round-lineups"])


@router.post("/{comp_id}/rounds/{round_number}/lineups/open-folder")
async def open_round_lineups_folder_endpoint(
    comp_id: str,
    round_number: int,
    open_os: bool = Query(default=True),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Ensure the OS folder for the round exists and open it in the file manager."""
    try:
        return await open_round_folder(db, comp_id, round_number, allow_os=open_os)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{comp_id}/rounds/{round_number}/lineups/check")
async def check_round_lineups_endpoint(
    comp_id: str,
    round_number: int,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Validate all teamsheets in the round folder and return OK / FALLOS / KO status per club."""
    try:
        return await check_round_teamsheets(db, comp_id, round_number)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{comp_id}/rounds/{round_number}/lineups/{team_id}/open-file")
async def open_team_lineup_file_endpoint(
    comp_id: str,
    round_number: int,
    team_id: str,
    open_os: bool = Query(default=True),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Open a team's `.txt` teamsheet in the host OS editor for manual correction."""
    try:
        return await open_team_teamsheet_file(
            db, comp_id, round_number, team_id, allow_os=open_os
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{comp_id}/rounds/{round_number}/lineups/{team_id}/auto-fix")
async def auto_fix_team_lineup_endpoint(
    comp_id: str,
    round_number: int,
    team_id: str,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Automatically fix all teamsheet errors on disk, save file, and sync DB lineup."""
    try:
        return await auto_fix_team_teamsheet(db, comp_id, round_number, team_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{comp_id}/rounds/{round_number}/lineups/{team_id}/generate-442t")
async def generate_team_442t_endpoint(
    comp_id: str,
    round_number: int,
    team_id: str,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Generate penalized 4-4-2 T ('indebida') file and DB lineup for a KO team."""
    try:
        return await generate_442t_for_team(db, comp_id, round_number, team_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{comp_id}/rounds/{round_number}/lineups/generate-442t-all")
async def generate_all_ko_442t_endpoint(
    comp_id: str,
    round_number: int,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Generate 4-4-2 T for every KO team missing a teamsheet in the round folder."""
    try:
        return await generate_442t_all_ko(db, comp_id, round_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
