# tests/test_api_quotas.py
"""Tests for quota enforcement functions (spec §9.5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from e2e_agent.service.models import ArtifactMeta, Job, Project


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


class TestCountConcurrentJobs:
    async def test_returns_zero_with_no_jobs(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import count_concurrent_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await count_concurrent_jobs(session, user.id)
            assert result == 0

    async def test_counts_running_jobs(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import count_concurrent_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            session.add(Job(project_id=project.id, mode="run", status="running"))
            session.add(Job(project_id=project.id, mode="run", status="completed"))
            await session.commit()
            result = await count_concurrent_jobs(session, user.id)
            assert result == 1


class TestCountMonthlyJobs:
    async def test_returns_zero_with_no_jobs(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import count_monthly_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await count_monthly_jobs(session, user.id)
            assert result == 0

    async def test_counts_jobs_this_month(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import count_monthly_jobs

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
            result = await count_monthly_jobs(session, user.id)
            assert result == 3


class TestSumDailyWalltime:
    async def test_returns_zero_with_no_jobs(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import sum_daily_walltime

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await sum_daily_walltime(session, user.id)
            assert result == 0.0

    async def test_sums_walltime(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import sum_daily_walltime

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
                    created_at=now - timedelta(hours=2),
                    completed_at=now - timedelta(hours=1),
                )
            )
            await session.commit()
            result = await sum_daily_walltime(session, user.id)
            assert result >= 3500.0


class TestSumArtifactStorage:
    async def test_returns_zero_with_no_artifacts(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import sum_artifact_storage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await sum_artifact_storage(session, user.id)
            assert result == 0

    async def test_sums_artifact_bytes(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import sum_artifact_storage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.flush()
            session.add(
                ArtifactMeta(
                    job_id=job.id,
                    kind="trace",
                    s3_key="traces/t1.zip",
                    sha256="a" * 64,
                    size_bytes=5000,
                    content_type="application/zip",
                )
            )
            session.add(
                ArtifactMeta(
                    job_id=job.id,
                    kind="screenshot",
                    s3_key="screenshots/s1.png",
                    sha256="b" * 64,
                    size_bytes=3000,
                    content_type="image/png",
                )
            )
            await session.commit()
            result = await sum_artifact_storage(session, user.id)
            assert result == 8000


class TestCheckArtifactStorage:
    async def test_allows_under_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_artifact_storage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await check_artifact_storage(session, user.id)
            assert result is True

    async def test_blocks_over_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_artifact_storage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.flush()
            session.add(
                ArtifactMeta(
                    job_id=job.id,
                    kind="trace",
                    s3_key="traces/t1.zip",
                    sha256="a" * 64,
                    size_bytes=2000,
                    content_type="application/zip",
                )
            )
            await session.commit()
            result = await check_artifact_storage(session, user.id, limit_bytes=1000)
            assert result is False


class TestGetQuotaUsage:
    async def test_returns_all_fields(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import get_quota_usage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            usage = await get_quota_usage(session, user.id)
            assert usage["concurrent_jobs"] == 0
            assert usage["monthly_jobs"] == 0
            assert usage["daily_walltime_s"] == 0.0
            assert usage["artifact_storage_bytes"] == 0

    async def test_reflects_actual_usage(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import get_quota_usage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            session.add(Job(project_id=project.id, mode="run", status="running"))
            session.add(Job(project_id=project.id, mode="run"))
            await session.commit()
            usage = await get_quota_usage(session, user.id)
            assert usage["concurrent_jobs"] == 1
            assert usage["monthly_jobs"] == 2


class TestArtifactStorageEnforcedOnJobCreate:
    async def test_blocks_when_storage_exceeded(self, api_app, api_user, api_client):
        from tests.conftest import auth_headers

        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/storage-test",
                base_url="https://s.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.flush()
            session.add(
                ArtifactMeta(
                    job_id=job.id,
                    kind="trace",
                    s3_key="traces/huge.zip",
                    sha256="a" * 64,
                    size_bytes=22_000_000_000,
                    content_type="application/zip",
                )
            )
            await session.commit()
            project_id = str(project.id)

        api_app.state.config.artifact_storage_limit_bytes = 21_474_836_480
        resp = await api_client.post(
            f"/api/projects/{project_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 429
        assert "artifact storage" in resp.json()["detail"]


class TestQuotaViolationAudit:
    async def test_audit_entry_on_concurrent_limit(self, api_app, api_user, api_client):
        from sqlalchemy import select

        from e2e_agent.service.models import AuditLog
        from tests.conftest import auth_headers

        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/audit-test",
                base_url="https://au.test",
            )
            session.add(project)
            await session.flush()
            for _ in range(2):
                session.add(Job(project_id=project.id, mode="run", status="running"))
            await session.commit()
            project_id = str(project.id)

        resp = await api_client.post(
            f"/api/projects/{project_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 429

        async with api_app.state.session_factory() as session:
            result = await session.execute(
                select(AuditLog).where(AuditLog.action == "quota_concurrent_blocked")
            )
            entry = result.scalar_one()
            assert entry.actor_id == user.id
            assert entry.target_id == project_id

    async def test_audit_entry_on_monthly_limit(self, api_app, api_user, api_client):
        from sqlalchemy import select

        from e2e_agent.service.models import AuditLog
        from tests.conftest import auth_headers

        user, token = api_user
        api_app.state.config.monthly_job_limit = 1
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/audit-m",
                base_url="https://aum.test",
            )
            session.add(project)
            await session.flush()
            session.add(Job(project_id=project.id, mode="run"))
            await session.commit()
            project_id = str(project.id)

        resp = await api_client.post(
            f"/api/projects/{project_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 429

        async with api_app.state.session_factory() as session:
            result = await session.execute(
                select(AuditLog).where(AuditLog.action == "quota_monthly_blocked")
            )
            entry = result.scalar_one()
            assert entry.actor_id == user.id
