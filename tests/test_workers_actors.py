"""Tests for dispatch_job actor and execute_job core logic."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import Base, create_session_factory
from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job, Project, User
from e2e_agent.service.workers.actors import _load_config, dispatch_job, execute_job

TEST_CONFIG = ServiceConfig(
    database_url="sqlite+aiosqlite:///:memory:",
    secret_key="test-secret-key-for-unit-tests-only!",
)

USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
PROJECT_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
JOB_ID = uuid.UUID("00000000-0000-0000-0000-000000000003")


@pytest.fixture
async def actor_engine(tmp_path):
    db_path = tmp_path / "actors_test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def actor_sf(actor_engine):
    return create_session_factory(actor_engine)


@pytest.fixture
async def seeded_job_id(actor_sf):
    async with actor_sf() as session:
        session.add_all(
            [
                User(id=USER_ID, email="u@e.com", password_hash="h"),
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


class TestExecuteJobSuccess:
    async def test_marks_completed(self, actor_sf, mock_redis, seeded_job_id):
        await execute_job(
            seeded_job_id,
            session_factory=actor_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
        )
        async with actor_sf() as session:
            job = await session.get(Job, JOB_ID)
            assert job.status == JobStatus.COMPLETED
            assert job.completed_at is not None

    async def test_emits_start_and_complete_events(self, actor_sf, mock_redis, seeded_job_id):
        await execute_job(
            seeded_job_id,
            session_factory=actor_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
        )
        assert mock_redis.publish.call_count >= 2

    async def test_starts_heartbeat(self, actor_sf, mock_redis, seeded_job_id):
        await execute_job(
            seeded_job_id,
            session_factory=actor_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
        )
        assert mock_redis.setex.call_count >= 1

    async def test_clears_cancel_key(self, actor_sf, mock_redis, seeded_job_id):
        await execute_job(
            seeded_job_id,
            session_factory=actor_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
        )
        mock_redis.delete.assert_called()

    async def test_calls_run_fn(self, actor_sf, mock_redis, seeded_job_id):
        called = False

        async def run_fn(bus):
            nonlocal called
            called = True

        await execute_job(
            seeded_job_id,
            session_factory=actor_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
            run_fn=run_fn,
        )
        assert called is True


class TestExecuteJobFailure:
    async def test_marks_failed_on_run_fn_error(self, actor_sf, mock_redis, seeded_job_id):
        async def failing_fn(bus):
            raise RuntimeError("boom")

        await execute_job(
            seeded_job_id,
            session_factory=actor_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
            run_fn=failing_fn,
        )
        async with actor_sf() as session:
            job = await session.get(Job, JOB_ID)
            assert job.status == JobStatus.FAILED
            assert job.completed_at is not None

    async def test_emits_job_failed_event(self, actor_sf, mock_redis, seeded_job_id):
        async def failing_fn(bus):
            raise RuntimeError("boom")

        await execute_job(
            seeded_job_id,
            session_factory=actor_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
            run_fn=failing_fn,
        )
        import json

        payloads = [json.loads(call[0][1]) for call in mock_redis.publish.call_args_list]
        types = [p["type"] for p in payloads]
        assert "JobFailed" in types


class TestExecuteJobMissing:
    async def test_noop_for_missing_job(self, actor_sf, mock_redis):
        await execute_job(
            str(uuid.uuid4()),
            session_factory=actor_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
        )
        mock_redis.publish.assert_not_called()


class TestExecuteJobConcurrency:
    async def test_rejects_at_limit(self, actor_sf, mock_redis):
        async with actor_sf() as session:
            user = User(id=USER_ID, email="u@e.com", password_hash="h")
            project = Project(
                id=PROJECT_ID,
                user_id=USER_ID,
                git_url="https://github.com/t/r",
                base_url="https://example.com",
            )
            session.add_all([user, project])
            await session.flush()
            for _ in range(2):
                session.add(
                    Job(
                        project_id=PROJECT_ID,
                        mode="run",
                        status=JobStatus.RUNNING,
                    )
                )
            target = Job(
                id=JOB_ID,
                project_id=PROJECT_ID,
                mode="run",
                status=JobStatus.QUEUED,
            )
            session.add(target)
            await session.commit()

        await execute_job(
            str(JOB_ID),
            session_factory=actor_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
        )
        async with actor_sf() as session:
            job = await session.get(Job, JOB_ID)
            assert job.status == JobStatus.FAILED


class TestDispatchJobActor:
    def test_is_dramatiq_actor(self):
        assert hasattr(dispatch_job, "send")
        assert hasattr(dispatch_job, "queue_name")

    def test_queue_name(self):
        from e2e_agent.service.workers.broker import JOB_QUEUE

        assert dispatch_job.queue_name == JOB_QUEUE

    def test_max_retries_zero(self):
        assert dispatch_job.options.get("max_retries", None) == 0


class TestLoadConfig:
    def test_loads_from_env(self, monkeypatch):
        monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
        monkeypatch.setenv("SECRET_KEY", "a" * 32)
        config = _load_config()
        assert config.database_url == "sqlite+aiosqlite:///:memory:"

    def test_raises_without_env(self, monkeypatch):
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.delenv("SECRET_KEY", raising=False)
        with pytest.raises(KeyError):
            _load_config()
