# tests/test_api_quotas.py
"""Tests for quota enforcement functions (spec §9.5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from e2e_agent.service.models import Job, Project


class TestCheckConcurrentJobs:
    async def test_allows_under_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_concurrent_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await check_concurrent_jobs(session, user.id)
            assert result is True

    async def test_blocks_at_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_concurrent_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            for _ in range(2):
                session.add(Job(project_id=project.id, mode="run", status="running"))
            await session.commit()
            result = await check_concurrent_jobs(session, user.id, limit=2)
            assert result is False


class TestCheckMonthlyJobs:
    async def test_allows_under_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_monthly_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await check_monthly_jobs(session, user.id)
            assert result is True

    async def test_blocks_at_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_monthly_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            for _ in range(3):
                session.add(Job(project_id=project.id, mode="run"))
            await session.commit()
            result = await check_monthly_jobs(session, user.id, limit=3)
            assert result is False


class TestCheckDailyWalltime:
    async def test_allows_under_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_daily_walltime

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await check_daily_walltime(session, user.id)
            assert result is True

    async def test_blocks_over_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_daily_walltime

        user, _ = api_user
        now = datetime.now(UTC)
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            session.add(
                Job(
                    project_id=project.id,
                    mode="run",
                    status="completed",
                    created_at=now - timedelta(hours=3),
                    completed_at=now - timedelta(hours=1),
                )
            )
            await session.commit()
            result = await check_daily_walltime(session, user.id, limit_seconds=3600)
            assert result is False


class TestQuotaConfig:
    def test_default_monthly_limit(self):
        from e2e_agent.service.config import ServiceConfig

        cfg = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
        )
        assert cfg.monthly_job_limit == 50

    def test_default_daily_walltime_limit(self):
        from e2e_agent.service.config import ServiceConfig

        cfg = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
        )
        assert cfg.daily_walltime_limit_s == 14400

    def test_default_artifact_storage_limit(self):
        from e2e_agent.service.config import ServiceConfig

        cfg = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
        )
        assert cfg.artifact_storage_limit_bytes == 21_474_836_480

    def test_custom_monthly_limit(self):
        from e2e_agent.service.config import ServiceConfig

        cfg = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
            monthly_job_limit=100,
        )
        assert cfg.monthly_job_limit == 100
