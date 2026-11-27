"""ARQ worker tasks for decoupled asynchronous match and matchday simulation."""

from __future__ import annotations

import json
import logging
from typing import Any

import redis.asyncio as aioredis
from arq.connections import RedisSettings
from esms_api.config import get_settings
from esms_api.db.orm_models import Match
from esms_api.db.session import get_session_factory
from esms_api.services.match_application_service import (
    MatchApplicationError,
    execute_and_apply_match,
)
from esms_engine import LineupValidationError, OrderParseError
from sqlalchemy import select

logger = logging.getLogger(__name__)


async def _revert_stuck_queued_match(
    match_id: str, session_factory: Any = None
) -> None:
    factory = session_factory or get_session_factory()
    async with factory() as revert_db:
        stuck = (
            await revert_db.execute(select(Match).where(Match.id == match_id).with_for_update())
        ).scalar_one_or_none()
        if (
            stuck is not None
            and stuck.status in ("QUEUED", "SIMULATING")
            and stuck.applied_at is None
        ):
            stuck.status = "SCHEDULED"
            await revert_db.commit()


async def simulate_match_job(
    ctx: dict[str, Any],
    match_id: str,
    seed: int | None = None,
    auto_fill_missing_lineups: bool = True,
) -> dict[str, Any]:
    """Execute match simulation idempotently inside PostgreSQL ACID transaction and publish events."""
    session_factory = ctx.get("session_factory") or get_session_factory()
    try:
        async with session_factory() as db:
            match, result = await execute_and_apply_match(
                db,
                match_id=match_id,
                seed=seed,
                auto_fill_missing_lineups=auto_fill_missing_lineups,
                allow_queued=True,
            )
            outcome = {
                "match_id": match.id,
                "status": match.status,
                "home_score": match.home_score,
                "away_score": match.away_score,
                "already_applied": result is None,
            }
            event_payloads = (
                [
                    {
                        "seq": ev.seq,
                        "minute": ev.minute,
                        "phase": ev.phase.value,
                        "event_type": ev.event_type.value,
                        "commentary": ev.commentary,
                    }
                    for ev in result.events
                ]
                if result is not None
                else []
            )
    except (MatchApplicationError, LineupValidationError, OrderParseError) as exc:
        await _revert_stuck_queued_match(match_id, session_factory=session_factory)
        return {
            "match_id": match_id,
            "status": "FAILED_NON_RETRYABLE",
            "error": str(exc),
            "already_applied": False,
        }
    except BaseException:
        try:
            await _revert_stuck_queued_match(match_id, session_factory=session_factory)
        except Exception:  # pragma: no cover
            logger.warning("Failed to revert QUEUED status for match %s", match_id, exc_info=True)
        raise

    redis_client = ctx.get("pubsub_redis") or ctx.get("redis")
    if event_payloads and redis_client is not None:
        channel = f"esms:match:{match_id}"
        try:
            for payload in event_payloads:
                await redis_client.publish(channel, json.dumps(payload, ensure_ascii=False))
        except Exception as exc:  # pragma: no cover - Redis publish must not retry committed DB work
            logger.warning("Redis publish failed for match %s after DB commit: %s", match_id, exc)

    return outcome


async def simulate_round_job(
    ctx: dict[str, Any],
    match_ids: list[str],
    seed_base: int | None = None,
    auto_fill_missing_lineups: bool = True,
) -> list[dict[str, Any]]:
    """Simulate a batch of matches sequentially without double counting or re-simulating applied ones."""
    session_factory = get_session_factory()
    async with session_factory() as db:
        rows = (
            await db.execute(select(Match.id, Match.status, Match.applied_at).where(Match.id.in_(match_ids)))
        ).all()
    status_by_id = {mid: (st, app_at) for mid, st, app_at in rows}

    outcomes: list[dict[str, Any]] = []
    for idx, mid in enumerate(match_ids):
        st, app_at = status_by_id.get(mid, (None, None))
        if st == "APPLIED" or app_at is not None:
            outcomes.append({"match_id": mid, "status": "APPLIED", "already_applied": True})
            continue
        seed = (seed_base + idx) if seed_base is not None else None
        outcomes.append(
            await simulate_match_job(
                ctx, mid, seed=seed, auto_fill_missing_lineups=auto_fill_missing_lineups
            )
        )
    return outcomes


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    ctx["pubsub_redis"] = aioredis.from_url(settings.redis_url, decode_responses=True)


async def shutdown(ctx: dict[str, Any]) -> None:
    redis_client = ctx.get("pubsub_redis")
    if redis_client is not None:
        await redis_client.aclose()


class WorkerSettings:
    """ARQ Worker configuration entrypoint: `arq esms_worker.tasks.WorkerSettings`."""

    functions = [simulate_match_job, simulate_round_job]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 1
    job_timeout = 120
