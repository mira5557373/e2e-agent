"""P3 Integration: quota enforcement across API and workers.

Validates spec §9.5: concurrent/monthly/walltime/storage limits.
"""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

from e2e_agent.service.models import ArtifactMeta, Job
from e2e_agent.service.routers.quotas import (
    check_artifact_storage,
    check_concurrent_jobs,
    check_daily_walltime,
    check_monthly_jobs,
)
from tests.conftest import auth_headers


class TestConcurrentJobQuota:
    async def test_allows_under_limit(self, api_app, api_user, p3_project):
        async with api_app.state.session_factory() as session:
            ok = await check_concurrent_jobs(session, api_user[0].id, limit=2)
        assert ok is True

    async def test_blocks_at_limit(self, api_app, api_user, p3_project):
        async with api_app.state.session_factory() as session:
            for i in range(2):
                session.add(
                    Job(
                        project_id=p3_project.id,
                        mode="run",
                        status="running",
                        prompt=f"concurrent-{i}",
                    )
                )
            await session.commit()
        async with api_app.state.session_factory() as session:
            ok = await check_concurrent_jobs(session, api_user[0].id, limit=2)
        assert ok is False

    async def test_completed_frees_slot(self, api_app, api_user, p3_project):
        async with api_app.state.session_factory() as session:
            session.add(
                Job(
                    project_id=p3_project.id,
                    mode="run",
                    status="completed",
                )
            )
            await session.commit()
        async with api_app.state.session_factory() as session:
            ok = await check_concurrent_jobs(session, api_user[0].id, limit=2)
        assert ok is True


class TestMonthlyJobQuota:
    async def test_allows_under_limit(self, api_app, api_user, p3_project):
        async with api_app.state.session_factory() as session:
            ok = await check_monthly_jobs(session, api_user[0].id, limit=50)
        assert ok is True

    async def test_blocks_at_limit(self, api_app, api_user, p3_project):
        async with api_app.state.session_factory() as session:
            for i in range(50):
                session.add(
                    Job(
                        project_id=p3_project.id,
                        mode="run",
                        status="completed",
                        prompt=f"monthly-{i}",
                    )
                )
            await session.commit()
        async with api_app.state.session_factory() as session:
            ok = await check_monthly_jobs(session, api_user[0].id, limit=50)
        assert ok is False


class TestWalltimeQuota:
    async def test_allows_under_limit(self, api_app, api_user, p3_project):
        async with api_app.state.session_factory() as session:
            ok = await check_daily_walltime(
                session,
                api_user[0].id,
                limit_seconds=3600,
            )
        assert ok is True

    async def test_blocks_when_exceeded(self, api_app, api_user, p3_project):
        """Walltime uses (completed_at - created_at) for today's completed jobs."""
        now = datetime.now(UTC)
        async with api_app.state.session_factory() as session:
            session.add(
                Job(
                    project_id=p3_project.id,
                    mode="run",
                    status="completed",
                    created_at=now - timedelta(hours=3),
                    completed_at=now,
                )
            )
            await session.commit()
        async with api_app.state.session_factory() as session:
            ok = await check_daily_walltime(
                session,
                api_user[0].id,
                limit_seconds=3600,
            )
        assert ok is False


class TestStorageQuota:
    async def test_allows_under_limit(self, api_app, api_user, p3_project, p3_job):
        async with api_app.state.session_factory() as session:
            ok = await check_artifact_storage(
                session,
                api_user[0].id,
                limit_bytes=21_474_836_480,
            )
        assert ok is True

    async def test_blocks_when_exceeded(self, api_app, api_user, p3_project, p3_job):
        async with api_app.state.session_factory() as session:
            session.add(
                ArtifactMeta(
                    job_id=p3_job.id,
                    kind="trace",
                    s3_key="artifacts/large.zip",
                    sha256="abc123",
                    size_bytes=22_000_000_000,
                    content_type="application/zip",
                )
            )
            await session.commit()
        async with api_app.state.session_factory() as session:
            ok = await check_artifact_storage(
                session,
                api_user[0].id,
                limit_bytes=21_474_836_480,
            )
        assert ok is False


class TestQuotaUsageEndpoint:
    async def test_returns_all_metrics(
        self,
        api_client: AsyncClient,
        api_user,
        p3_project,
    ):
        _, token = api_user
        resp = await api_client.get("/api/me/quotas", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert "concurrent_jobs" in data
        assert "monthly_jobs" in data
        assert "daily_walltime_s" in data
        assert "artifact_storage_bytes" in data
