"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _resolve_env_files() -> tuple[str, ...]:
    """Resolve repo-root and CWD .env paths regardless of launch working directory."""
    resolved = Path(__file__).resolve()
    candidates: list[Path] = []
    if len(resolved.parents) > 4:
        repo_env = resolved.parents[4] / ".env"
        if repo_env.is_file():
            candidates.append(repo_env)
    cwd_env = Path(".env").resolve()
    if cwd_env.is_file() and cwd_env not in candidates:
        candidates.append(cwd_env)
    return tuple(str(path) for path in candidates) or (".env",)


class Settings(BaseSettings):
    """Typed runtime configuration for API and worker."""

    model_config = SettingsConfigDict(
        env_file=_resolve_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_secret_key: str = "esms-modern-dev-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120
    refresh_token_expire_days: int = 7

    database_url: str = "postgresql+asyncpg://esms:esms_dev_pass@localhost:5432/esms_modern"
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    max_import_bytes: int = 5 * 1024 * 1024
    lineups_base_dir: str = "alineaciones"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
