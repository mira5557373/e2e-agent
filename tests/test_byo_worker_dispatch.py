"""Tests for BYO path in execute_job (spec §9.6)."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from e2e_agent.service.auth.vault import PATVault
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import Base, create_session_factory
from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import PAT, Job, Project, User

TEST_SECRET = "test-secret-key-for-byo-dispatch-tests!"

TEST_CONFIG = ServiceConfig(
    database_url="sqlite+aiosqlite:///:memory:",
    secret_key=TEST_SECRET,
)

USER_ID = uuid.UUID("00000000-0000-0000-0000-100000000001")
BYO_PROJECT_ID = uuid.UUID("00000000-0000-0000-0000-100000000002")
MANAGED_PROJECT_ID = uuid.UUID("00000000-0000-0000-0000-100000000003")
BYO_JOB_ID = uuid.UUID("00000000-0000-0000-0000-100000000004")
MANAGED_JOB_ID = uuid.UUID("00000000-0000-0000-0000-100000000005")


@pytest.fixture
async def byo_engine(tmp_path):
    db_path = tmp_path / "byo_dispatch_test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def byo_sf(byo_engine):
    return create_session_factory(byo_engine)


@pytest.fixture
def mock_redis():
    r = AsyncMock()
    r.publish = AsyncMock(return_value=1)
    r.setex = AsyncMock()
    r.exists = AsyncMock(return_value=0)
    r.delete = AsyncMock()
    r.set = AsyncMock()
    return r


@pytest.fixture
async def seeded_byo_job(byo_sf):
    """Create a BYO project with PAT and a queued job."""
    vault = PATVault(TEST_SECRET)
    ct, kid = vault.encrypt("ghp_test_token")

    async with byo_sf() as session:
        session.add_all(
            [
                User(id=USER_ID, email="byo@example.com", password_hash="hash"),
                Project(
                    id=BYO_PROJECT_ID,
                    user_id=USER_ID,
                    git_url="https://github.com/acme/webapp.git",
                    base_url="https://webapp.example.com",
                    runner_mode="byo",
                ),
            ]
        )
        await session.flush()
        session.add(
            PAT(
                user_id=USER_ID,
                project_id=BYO_PROJECT_ID,
                ciphertext=ct,
                key_id=kid,
            )
        )
        session.add(
            Job(
                id=BYO_JOB_ID,
                project_id=BYO_PROJECT_ID,
                mode="run",
                status="queued",
                feedback_signing_key="aa" * 32,
            )
        )
        await session.commit()
    return str(BYO_JOB_ID)


@pytest.fixture
async def seeded_managed_job(byo_sf):
    """Create a managed project and a queued job."""
    async with byo_sf() as session:
        session.add_all(
            [
                User(id=USER_ID, email="managed@example.com", password_hash="hash"),
                Project(
                    id=MANAGED_PROJECT_ID,
                    user_id=USER_ID,
                    git_url="https://github.com/acme/managed.git",
                    base_url="https://managed.example.com",
                    runner_mode="managed",
                ),
            ]
        )
        await session.flush()
        session.add(
            Job(
                id=MANAGED_JOB_ID,
                project_id=MANAGED_PROJECT_ID,
                mode="run",
                status="queued",
            )
        )
        await session.commit()
    return str(MANAGED_JOB_ID)


class TestByoWorkerDispatch:
    async def test_byo_job_marked_awaiting_feedback(self, byo_sf, mock_redis, seeded_byo_job):
        from e2e_agent.service.byo.github_client import StubGitHubClient
        from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend
        from e2e_agent.service.workers.actors import execute_job

        await execute_job(
            seeded_byo_job,
            session_factory=byo_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
            github_client=StubGitHubClient(),
            sandbox_backend=StubSandboxBackend(),
        )
        async with byo_sf() as session:
            job = await session.get(Job, BYO_JOB_ID)
            assert job.status == JobStatus.AWAITING_FEEDBACK

    async def test_byo_job_sets_completed_at(self, byo_sf, mock_redis, seeded_byo_job):
        from e2e_agent.service.byo.github_client import StubGitHubClient
        from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend
        from e2e_agent.service.workers.actors import execute_job

        await execute_job(
            seeded_byo_job,
            session_factory=byo_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
            github_client=StubGitHubClient(),
            sandbox_backend=StubSandboxBackend(),
        )
        async with byo_sf() as session:
            job = await session.get(Job, BYO_JOB_ID)
            assert job.completed_at is not None

    async def test_managed_job_not_affected(self, byo_sf, mock_redis, seeded_managed_job):
        """Managed jobs still use the default run_fn path."""
        from e2e_agent.service.workers.actors import execute_job

        await execute_job(
            seeded_managed_job,
            session_factory=byo_sf,
            redis=mock_redis,
            config=TEST_CONFIG,
        )
        async with byo_sf() as session:
            job = await session.get(Job, MANAGED_JOB_ID)
            assert job.status == JobStatus.COMPLETED
