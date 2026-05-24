"""Tests for workers package exports and integration smoke test."""

from __future__ import annotations

import json
import uuid
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import Base, create_session_factory
from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import EventRow, Job, Project, User
from e2e_agent.service.workers import __all__ as workers_all
from e2e_agent.service.workers.actors import execute_job

EXPECTED_EXPORTS = {
    "CANCEL_KEY_PREFIX",
    "CANCEL_TTL",
    "EVENTS_CHANNEL_PREFIX",
    "EventRelay",
    "FPS_LEVEL_MAP",
    "HEARTBEAT_PREFIX",
    "Heartbeat",
    "JOB_QUEUE",
    "MAX_JOB_TIME_MS",
    "check_user_concurrency",
    "clear_cancel",
    "configure_broker",
    "configure_stub_broker",
    "create_crash_handler",
    "is_cancelled",
    "load_job_with_project",
    "mark_cancelled",
    "mark_completed",
    "mark_failed",
    "mark_job_crashed",
    "mark_running",
    "request_cancel",
    "ScreencastControlWatcher",
    "serialize_event",
    "watch_cancel",
}


class TestWorkerExports:
    def test_all_expected_symbols(self):
        assert set(workers_all) == EXPECTED_EXPORTS

    def test_all_importable(self):
        import e2e_agent.service.workers as mod

        for name in EXPECTED_EXPORTS:
            assert hasattr(mod, name), f"Missing export: {name}"

    def test_actors_importable_separately(self):
        from e2e_agent.service.workers.actors import dispatch_job, execute_job

        assert callable(execute_job)
        assert hasattr(dispatch_job, "send")


USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
PROJECT_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
JOB_ID = uuid.UUID("00000000-0000-0000-0000-000000000003")

TEST_CONFIG = ServiceConfig(
    database_url="sqlite+aiosqlite:///:memory:",
    secret_key="test-secret-key-for-unit-tests-only!",
)


@pytest.fixture
async def smoke_engine(tmp_path):
    db_path = tmp_path / "smoke_test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def smoke_sf(smoke_engine):
    return create_session_factory(smoke_engine)


@pytest.fixture
async def smoke_job_id(smoke_sf):
    async with smoke_sf() as session:
        session.add_all(
            [
                User(id=USER_ID, email="smoke@test.com", password_hash="h"),
                Project(
                    id=PROJECT_ID,
                    user_id=USER_ID,
                    git_url="https://github.com/t/r",
                    base_url="https://example.com",
                ),
                Job(id=JOB_ID, project_id=PROJECT_ID, mode="run", status=JobStatus.QUEUED),
            ]
        )
        await session.commit()
    return str(JOB_ID)


@pytest.fixture
def mock_redis():
    r = AsyncMock()
    r.publish = AsyncMock(return_value=1)
    r.setex = AsyncMock()
    r.exists = AsyncMock(return_value=0)
    r.delete = AsyncMock()
    r.set = AsyncMock()
    return r


class TestSmoke:
    async def test_full_success_pipeline(self, smoke_sf, mock_redis, smoke_job_id):
        events_seen = []

        async def run_fn(bus):
            events_seen.append("run_fn_called")

        await execute_job(
            smoke_job_id,
            session_factory=smoke_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
            run_fn=run_fn,
        )

        assert "run_fn_called" in events_seen

        async with smoke_sf() as session:
            job = await session.get(Job, JOB_ID)
            assert job.status == JobStatus.COMPLETED

        assert mock_redis.publish.call_count >= 2
        assert mock_redis.setex.call_count >= 1

        payloads = [json.loads(call[0][1]) for call in mock_redis.publish.call_args_list]
        types = [p["type"] for p in payloads]
        assert "JobStarted" in types
        assert "JobCompleted" in types

    async def test_full_failure_pipeline(self, smoke_sf, mock_redis, smoke_job_id):
        async def failing_fn(bus):
            raise ValueError("test error")

        await execute_job(
            smoke_job_id,
            session_factory=smoke_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
            run_fn=failing_fn,
        )

        async with smoke_sf() as session:
            job = await session.get(Job, JOB_ID)
            assert job.status == JobStatus.FAILED

        payloads = [json.loads(call[0][1]) for call in mock_redis.publish.call_args_list]
        types = [p["type"] for p in payloads]
        assert "JobStarted" in types
        assert "JobFailed" in types
        failed = next(p for p in payloads if p["type"] == "JobFailed")
        assert failed["reason"] == "ValueError"
        assert "test error" in failed["error"]

    async def test_events_persisted_to_db(self, smoke_sf, smoke_engine, mock_redis, smoke_job_id):
        await execute_job(
            smoke_job_id,
            session_factory=smoke_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
        )

        async with smoke_sf() as session:
            rows = (await session.execute(select(EventRow))).scalars().all()
            assert len(rows) >= 2
            types = {r.type for r in rows}
            assert "JobStarted" in types
            assert "JobCompleted" in types
