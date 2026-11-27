"""Worker idempotency tests ensuring duplicate job retries never double-count stats."""

from __future__ import annotations

from pathlib import Path

import pytest
from esms_api.db.orm_models import Base, Match, Player, Standing
from esms_api.services.demo_seed import seed_demo_league
from esms_worker import tasks as worker_tasks
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest.mark.asyncio
async def test_simulate_match_job_retry_is_strictly_idempotent(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "worker_idem.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}", echo=False)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with factory() as db:
        seed_info = await seed_demo_league(db)
        match = (
            await db.execute(
                select(Match).where(Match.competition_id == seed_info["competition_id"]).limit(1)
            )
        ).scalars().first()
        assert match is not None
        match_id = match.id

    # Point worker session factory to isolated test DB cleanly
    monkeypatch.setattr(worker_tasks, "get_session_factory", lambda: factory)

    first_run = await worker_tasks.simulate_match_job({}, match_id, seed=5150)
    assert first_run["status"] == "APPLIED"
    assert first_run["already_applied"] is False

    # Snapshot standings & player games after 1st execution
    async with factory() as db:
        standings_1 = {
            s.team_id: (s.played, s.points, s.gf, s.ga)
            for s in (await db.execute(select(Standing))).scalars().all()
        }
        total_games_1 = sum(p.gam for p in (await db.execute(select(Player))).scalars().all())
        total_dp_1 = sum(p.dp for p in (await db.execute(select(Player))).scalars().all())

    # Simulate ARQ retry of exact same job
    second_run = await worker_tasks.simulate_match_job({}, match_id, seed=5150)
    assert second_run["already_applied"] is True

    # Verify zero double counting!
    async with factory() as db:
        standings_2 = {
            s.team_id: (s.played, s.points, s.gf, s.ga)
            for s in (await db.execute(select(Standing))).scalars().all()
        }
        total_games_2 = sum(p.gam for p in (await db.execute(select(Player))).scalars().all())
        total_dp_2 = sum(p.dp for p in (await db.execute(select(Player))).scalars().all())

    assert standings_1 == standings_2
    assert total_games_1 == total_games_2
    assert total_dp_1 == total_dp_2

    await engine.dispose()


@pytest.mark.asyncio
async def test_simulate_match_job_respects_auto_fill_false_and_handles_redis_publish_error(
    tmp_path: Path, monkeypatch
) -> None:
    db_path = tmp_path / "worker_failures.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}", echo=False)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with factory() as db:
        seed_info = await seed_demo_league(db)
        matches = (
            await db.execute(
                select(Match).where(Match.competition_id == seed_info["competition_id"]).limit(2)
            )
        ).scalars().all()
        assert len(matches) == 2
        m_missing, m_ok = matches[0], matches[1]
        m_missing.status = "QUEUED"
        m_ok.status = "QUEUED"
        await db.commit()
        missing_id, ok_id = m_missing.id, m_ok.id

    monkeypatch.setattr(worker_tasks, "get_session_factory", lambda: factory)

    # 1) auto_fill_missing_lineups=False fails cleanly and reverts QUEUED -> SCHEDULED
    fail_out = await worker_tasks.simulate_match_job(
        {}, missing_id, seed=101, auto_fill_missing_lineups=False
    )
    assert fail_out["status"] == "FAILED_NON_RETRYABLE"
    async with factory() as db:
        reverted = (await db.execute(select(Match).where(Match.id == missing_id))).scalar_one()
        assert reverted.status == "SCHEDULED"

    # 2) Redis publish error after DB commit does not raise or roll back committed match
    class _BrokenRedis:
        async def publish(self, _ch: str, _msg: str) -> None:
            raise ConnectionError("redis down")

    ok_out = await worker_tasks.simulate_match_job(
        {"redis": _BrokenRedis()}, ok_id, seed=202, auto_fill_missing_lineups=True
    )
    assert ok_out["status"] == "APPLIED"
    assert ok_out["already_applied"] is False

    # 3) simulate_round_job skips already-APPLIED matches without incrementing blocked_resim_attempts
    batch_out = await worker_tasks.simulate_round_job(
        {}, [ok_id], seed_base=303, auto_fill_missing_lineups=True
    )
    assert batch_out[0]["already_applied"] is True
    async with factory() as db:
        applied_m = (await db.execute(select(Match).where(Match.id == ok_id))).scalar_one()
        assert applied_m.stats_summary_json["integrity"]["blocked_resim_attempts"] == 0

    await engine.dispose()
