"""Async SQLAlchemy engine and session lifecycle helpers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from esms_api.config import get_settings
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def enable_sqlite_foreign_keys(engine: AsyncEngine) -> None:
    """Ensure SQLite connections enforce FOREIGN KEY constraints."""

    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()


@lru_cache
def get_engine(database_url: str | None = None) -> AsyncEngine:
    """Create or return cached async database engine."""
    url = database_url or get_settings().database_url
    connect_args = {"timeout": 30} if url.startswith("sqlite") else {}
    engine = create_async_engine(url, echo=False, pool_pre_ping=True, connect_args=connect_args)
    if url.startswith("sqlite"):
        enable_sqlite_foreign_keys(engine)
    return engine


@lru_cache
def get_session_factory(database_url: str | None = None) -> async_sessionmaker[AsyncSession]:
    """Create or return cached async session factory."""
    return async_sessionmaker(get_engine(database_url), expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding an AsyncSession per request."""
    factory = get_session_factory()
    async with factory() as session:
        yield session
