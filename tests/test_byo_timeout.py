# tests/test_byo_timeout.py
"""Tests for BYO feedback timeout task (spec §9.6 — 30 min default)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import PAT, Job, Project


@pytest.fixture
async def timeout_setup(api_app, api_user):
    """Create BYO jobs: one stale (awaiting > timeout), one fresh."""
    user, _ = api_user
    async with api_app.state.session_factory() as session:
        project = Project(
            user_id=user.id,
            git_url="https://github.com/acme/webapp.git",
            base_url="https://webapp.example.com",
            runner_mode="byo",
        )
        session.add(project)
        await session.flush()
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(api_app.state.config.secret_key)
        ct, kid = vault.encrypt("ghp_test")
        session.add(PAT(user_id=user.id, project_id=project.id, ciphertext=ct, key_id=kid))
        stale_job = Job(
            project_id=project.id,
            mode="run",
            status=JobStatus.AWAITING_FEEDBACK,
            feedback_signing_key="aa" * 32,
            completed_at=datetime.now(UTC) - timedelta(seconds=3600),
        )
        fresh_job = Job(
            project_id=project.id,
            mode="run",
            status=JobStatus.AWAITING_FEEDBACK,
            feedback_signing_key="bb" * 32,
            completed_at=datetime.now(UTC) - timedelta(seconds=60),
        )
        session.add_all([stale_job, fresh_job])
        await session.commit()
        await session.refresh(stale_job)
        await session.refresh(fresh_job)
    return stale_job.id, fresh_job.id, api_app


class TestExpireStaleByoJobs:
    @pytest.mark.asyncio
    async def test_stale_job_marked_failed(self, timeout_setup):
        from e2e_agent.service.byo.timeout import expire_stale_byo_jobs

        stale_id, _, app = timeout_setup
        count = await expire_stale_byo_jobs(
            session_factory=app.state.session_factory,
            timeout_s=1800,
        )
        assert count == 1
        async with app.state.session_factory() as session:
            job = await session.get(Job, stale_id)
            assert job.status == JobStatus.FAILED

    @pytest.mark.asyncio
    async def test_fresh_job_untouched(self, timeout_setup):
        from e2e_agent.service.byo.timeout import expire_stale_byo_jobs

        _, fresh_id, app = timeout_setup
        await expire_stale_byo_jobs(
            session_factory=app.state.session_factory,
            timeout_s=1800,
        )
        async with app.state.session_factory() as session:
            job = await session.get(Job, fresh_id)
            assert job.status == JobStatus.AWAITING_FEEDBACK

    @pytest.mark.asyncio
    async def test_returns_count_of_expired(self, timeout_setup):
        from e2e_agent.service.byo.timeout import expire_stale_byo_jobs

        _, _, app = timeout_setup
        count = await expire_stale_byo_jobs(
            session_factory=app.state.session_factory,
            timeout_s=1800,
        )
        assert count == 1

    @pytest.mark.asyncio
    async def test_no_stale_jobs(self, timeout_setup):
        from e2e_agent.service.byo.timeout import expire_stale_byo_jobs

        _, _, app = timeout_setup
        count = await expire_stale_byo_jobs(
            session_factory=app.state.session_factory,
            timeout_s=7200,  # 2 hours — nothing is stale
        )
        assert count == 0
