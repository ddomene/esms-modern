"""FastAPI application entrypoint for ESMS Modern."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import sqlalchemy as sa
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from esms_api.auth.security import get_validated_secret_key
from esms_api.config import get_settings
from esms_api.db.orm_models import Base, TournamentTemplate
from esms_api.db.session import get_engine
from esms_api.routers import auth, imports, leagues, lineups, matches, round_lineups, teams, ws

logger = logging.getLogger(__name__)
settings = get_settings()


async def _ensure_schema_columns() -> None:
    """Safely ensure backward-compatible columns exist on pre-existing dev/prod databases."""
    try:
        engine = get_engine()
        async with engine.begin() as conn:

            def _sync_migrate(sync_conn: sa.Connection) -> None:
                Base.metadata.create_all(sync_conn, checkfirst=True)
                insp = sa.inspect(sync_conn)
                dt_type = (
                    "TIMESTAMP WITH TIME ZONE"
                    if sync_conn.dialect.name == "postgresql"
                    else "DATETIME"
                )
                table_specs: dict[str, tuple[tuple[str, str], ...]] = {
                    "teams": (
                        ("crest_url", "VARCHAR(500)"),
                        ("manager_name", "VARCHAR(120)"),
                        ("stadium_name", "VARCHAR(120)"),
                        ("last_updtr_label", "VARCHAR(160)"),
                        ("last_updtr_mode", "VARCHAR(32)"),
                        ("last_updtr_at", dt_type),
                        ("last_full_updtr_at", dt_type),
                    ),
                    "leagues": (
                        ("rerater_last_at", dt_type),
                        ("rerater_last_period_key", "VARCHAR(80)"),
                        ("rerater_last_label", "VARCHAR(160)"),
                        ("rerater_season_cycle", "INTEGER NOT NULL DEFAULT 1"),
                        ("rerater_season_started_at", dt_type),
                    ),
                    "lineups": (
                        ("aggression", "INTEGER NOT NULL DEFAULT 10"),
                    ),
                }
                for table_name, specs in table_specs.items():
                    if not insp.has_table(table_name):
                        continue
                    existing = {c["name"] for c in insp.get_columns(table_name)}
                    for col_name, col_type in specs:
                        if col_name not in existing:
                            sync_conn.execute(
                                sa.text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}")
                            )
                TournamentTemplate.__table__.create(sync_conn, checkfirst=True)

            await conn.run_sync(_sync_migrate)
    except Exception:  # noqa: BLE001
        logger.warning("Skipping startup schema column sync", exc_info=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    get_validated_secret_key()
    await _ensure_schema_columns()
    yield


app = FastAPI(
    title="ESMS Modern API",
    version="0.1.0",
    description="API REST y streaming en vivo del simulador ESMS Modern.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return structured JSON errors instead of opaque plain-text HTTP 500s."""
    logger.exception("Unhandled error in %s %s", request.method, request.url.path)
    is_dev = get_settings().app_env.strip().lower() in ("development", "dev", "test", "testing")
    if isinstance(exc, (SQLAlchemyError, OSError)):
        return JSONResponse(
            status_code=500,
            content={
                "detail": (
                    f"Error de base de datos/E-S en la API ({type(exc).__name__}). Revisa DATABASE_URL o .env."
                    if is_dev
                    else "Error de base de datos o E/S en el servidor."
                )
            },
        )
    return JSONResponse(
        status_code=500,
        content={
            "detail": (
                f"Error interno del servidor ({type(exc).__name__}): {exc}"
                if is_dev
                else "Error interno del servidor."
            )
        },
    )

app.include_router(auth.router)
app.include_router(leagues.router)
app.include_router(teams.router)
app.include_router(lineups.router)
app.include_router(round_lineups.router)
app.include_router(matches.router)
app.include_router(imports.router)
app.include_router(ws.router)


@app.get("/api/health")
async def health() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok", "service": "esms-api", "version": "0.1.0"}
