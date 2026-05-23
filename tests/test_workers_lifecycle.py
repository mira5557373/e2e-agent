"""Tests for job lifecycle status transitions."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from e2e_agent.service.database import Base, create_session_factory
from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job, Project, User
from e2e_agent.service.workers.lifecycle import (
    check_user_concurrency,
    load_job_with_project,
    mark_cancelled,
    mark_completed,
    mark_failed,
    mark_running,
)

USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
PROJECT_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
JOB_ID = uuid.UUID("00000000-0000-0000-0000-000000000003")


@pytest.fixture
async def lc_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def lc_session(lc_engine):
    factory = create_session_factory(lc_engine)
    async with factory() as session:
        user = User(id=USER_ID, email="u@e.com", password_hash="h")
        project = Project(
            id=PROJECT_ID,
            user_id=USER_ID,
            git_url="https://github.com/t/r",
            base_url="https://example.com",
        )
        job = Job(id=JOB_ID, project_id=PROJECT_ID, mode="run", status=JobStatus.QUEUED)
        session.add_all([user, project, job])
        await session.commit()
        yield session


class TestMarkRunning:
    async def test_updates_status(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        await lc_session.refresh(await lc_session.get(Job, JOB_ID))
        job = await lc_session.get(Job, JOB_ID)
        assert job.status == JobStatus.RUNNING

    async def test_noop_for_missing_job(self, lc_session):
        await mark_running(lc_session, str(uuid.uuid4()))  # Should not raise

    async def test_does_not_override_cancelled(self, lc_session):
        await mark_cancelled(lc_session, str(JOB_ID))
        await mark_running(lc_session, str(JOB_ID))
        job = await lc_session.get(Job, JOB_ID)
        assert job.status == JobStatus.CANCELLED


class TestMarkCompleted:
    async def test_updates_status_and_timestamp(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        await mark_completed(lc_session, str(JOB_ID))
        job = await lc_session.get(Job, JOB_ID)
        assert job.status == JobStatus.COMPLETED
        assert job.completed_at is not None

    async def test_does_not_override_cancelled(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        await mark_cancelled(lc_session, str(JOB_ID))
        await mark_completed(lc_session, str(JOB_ID))
        job = await lc_session.get(Job, JOB_ID)
        assert job.status == JobStatus.CANCELLED

    async def test_does_not_override_failed(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        await mark_failed(lc_session, str(JOB_ID))
        await mark_completed(lc_session, str(JOB_ID))
        job = await lc_session.get(Job, JOB_ID)
        assert job.status == JobStatus.FAILED


class TestMarkFailed:
    async def test_updates_status_and_timestamp(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        await mark_failed(lc_session, str(JOB_ID))
        job = await lc_session.get(Job, JOB_ID)
        assert job.status == JobStatus.FAILED
        assert job.completed_at is not None

    async def test_does_not_override_completed(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        await mark_completed(lc_session, str(JOB_ID))
        await mark_failed(lc_session, str(JOB_ID))
        job = await lc_session.get(Job, JOB_ID)
        assert job.status == JobStatus.COMPLETED

    async def test_does_not_override_cancelled(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        await mark_cancelled(lc_session, str(JOB_ID))
        await mark_failed(lc_session, str(JOB_ID))
        job = await lc_session.get(Job, JOB_ID)
        assert job.status == JobStatus.CANCELLED


class TestMarkCancelled:
    async def test_updates_status_and_timestamp(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        await mark_cancelled(lc_session, str(JOB_ID))
        job = await lc_session.get(Job, JOB_ID)
        assert job.status == JobStatus.CANCELLED
        assert job.completed_at is not None

    async def test_does_not_override_completed(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        await mark_completed(lc_session, str(JOB_ID))
        await mark_cancelled(lc_session, str(JOB_ID))
        job = await lc_session.get(Job, JOB_ID)
        assert job.status == JobStatus.COMPLETED

    async def test_does_not_override_failed(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        await mark_failed(lc_session, str(JOB_ID))
        await mark_cancelled(lc_session, str(JOB_ID))
        job = await lc_session.get(Job, JOB_ID)
        assert job.status == JobStatus.FAILED


class TestLoadJobWithProject:
    async def test_returns_job_and_project(self, lc_session):
        result = await load_job_with_project(lc_session, str(JOB_ID))
        assert result is not None
        job, project = result
        assert job.id == JOB_ID
        assert project.id == PROJECT_ID

    async def test_returns_none_for_missing_job(self, lc_session):
        result = await load_job_with_project(lc_session, str(uuid.uuid4()))
        assert result is None


class TestCheckUserConcurrency:
    async def test_under_limit_when_queued(self, lc_session):
        ok = await check_user_concurrency(lc_session, USER_ID, 2)
        assert ok is True

    async def test_under_limit_with_one_running(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        ok = await check_user_concurrency(lc_session, USER_ID, 2)
        assert ok is True

    async def test_at_limit(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        job2 = Job(project_id=PROJECT_ID, mode="run", status=JobStatus.RUNNING)
        lc_session.add(job2)
        await lc_session.commit()
        ok = await check_user_concurrency(lc_session, USER_ID, 2)
        assert ok is False

    async def test_completed_jobs_dont_count(self, lc_session):
        await mark_running(lc_session, str(JOB_ID))
        await mark_completed(lc_session, str(JOB_ID))
        ok = await check_user_concurrency(lc_session, USER_ID, 2)
        assert ok is True
