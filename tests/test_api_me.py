"""Tests for user-facing /me endpoints (spec §9.5)."""

from __future__ import annotations

from e2e_agent.service.models import Job, Project
from tests.conftest import auth_headers


class TestGetMyQuotas:
    async def test_returns_quota_usage(self, api_app, api_client, api_user):
        user, token = api_user
        resp = await api_client.get("/api/me/quotas", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["concurrent_jobs"] == 0
        assert data["concurrent_limit"] == 2
        assert data["monthly_jobs"] == 0
        assert data["monthly_limit"] == 50
        assert data["daily_walltime_s"] == 0.0
        assert data["daily_walltime_limit_s"] == 14400
        assert data["artifact_storage_bytes"] == 0
        assert data["artifact_storage_limit_bytes"] == 21_474_836_480

    async def test_reflects_running_jobs(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/me",
                base_url="https://me.test",
            )
            session.add(project)
            await session.flush()
            session.add(Job(project_id=project.id, mode="run", status="running"))
            await session.commit()
        resp = await api_client.get("/api/me/quotas", headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["concurrent_jobs"] == 1

    async def test_rejects_unauthenticated(self, api_client):
        resp = await api_client.get("/api/me/quotas")
        assert resp.status_code in (401, 403)
