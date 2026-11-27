"""Authentication endpoints (initial admin bootstrap, register, login, token refresh, profile)."""

from __future__ import annotations

from esms_api.auth.security import (
    create_token,
    decode_token,
    get_current_user,
    hash_password,
    verify_password,
)
from esms_api.db.orm_models import User
from esms_api.db.session import get_db
from esms_api.schemas import (
    AdminSetupRequest,
    AdminSetupStatusResponse,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserPublic,
)
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/auth", tags=["auth"])


async def _admin_count(db: AsyncSession) -> int:
    count = (
        await db.execute(
            select(func.count()).select_from(User).where(User.role == "ADMIN")
        )
    ).scalar_one()
    return int(count or 0)


@router.get("/setup-status", response_model=AdminSetupStatusResponse)
async def get_admin_setup_status(
    db: AsyncSession = Depends(get_db),
) -> AdminSetupStatusResponse:
    """Return whether an ADMIN user is already registered in the database."""
    has_admin = (await _admin_count(db)) > 0
    return AdminSetupStatusResponse(admin_exists=has_admin, needs_setup=not has_admin)


@router.get("/setup-admin")
async def get_setup_admin_form_guard(
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Allow access to the initial admin setup form ONLY when no ADMIN exists; otherwise 404."""
    if (await _admin_count(db)) > 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="404 Not Found",
        )
    return {
        "needs_setup": True,
        "detail": "No existe ningún administrador registrado. Completa el alta inicial.",
    }


@router.post(
    "/setup-admin",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
async def setup_initial_admin(
    payload: AdminSetupRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Create the initial ADMIN account if and only if no ADMIN exists yet; otherwise return 404."""
    if (await _admin_count(db)) > 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="404 Not Found",
        )

    username = payload.username.strip()
    email = payload.email.strip().lower()
    existing = (
        await db.execute(
            select(User).where(
                or_(User.username == username, func.lower(User.email) == email)
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Usuario o correo electrónico ya registrado.",
        )

    user = User(
        email=email,
        username=username,
        password_hash=hash_password(payload.password),
        role="ADMIN",
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if (await _admin_count(db)) > 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="404 Not Found",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Usuario o correo electrónico ya registrado.",
        ) from exc
    await db.refresh(user)
    return TokenResponse(
        access_token=create_token(user.id, user.role, "access"),
        refresh_token=create_token(user.id, user.role, "refresh"),
        user=UserPublic(
            id=user.id, email=user.email, username=user.username, role=user.role
        ),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    username = payload.username.strip()
    email = payload.email.strip().lower()
    assigned_role = payload.role if payload.role in ("MANAGER", "VIEWER") else "MANAGER"
    existing = (
        await db.execute(
            select(User).where(
                or_(User.username == username, func.lower(User.email) == email)
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Usuario o correo electrónico ya registrado.")

    user = User(
        email=email,
        username=username,
        password_hash=hash_password(payload.password),
        role=assigned_role,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409, detail="Usuario o correo electrónico ya registrado."
        ) from exc
    await db.refresh(user)
    return TokenResponse(
        access_token=create_token(user.id, user.role, "access"),
        refresh_token=create_token(user.id, user.role, "refresh"),
        user=UserPublic(id=user.id, email=user.email, username=user.username, role=user.role),
    )


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    username = payload.username.strip()
    user = (
        await db.execute(select(User).where(User.username == username))
    ).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Credenciales incorrectas.")

    return TokenResponse(
        access_token=create_token(user.id, user.role, "access"),
        refresh_token=create_token(user.id, user.role, "refresh"),
        user=UserPublic(id=user.id, email=user.email, username=user.username, role=user.role),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(
    payload: RefreshRequest, db: AsyncSession = Depends(get_db)
) -> TokenResponse:
    claims = decode_token(payload.refresh_token, expected_type="refresh")
    user = (await db.execute(select(User).where(User.id == claims["sub"]))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="Usuario no encontrado.")
    return TokenResponse(
        access_token=create_token(user.id, user.role, "access"),
        refresh_token=create_token(user.id, user.role, "refresh"),
        user=UserPublic(id=user.id, email=user.email, username=user.username, role=user.role),
    )


@router.get("/me", response_model=UserPublic)
async def me(user: User = Depends(get_current_user)) -> UserPublic:
    return UserPublic(id=user.id, email=user.email, username=user.username, role=user.role)
