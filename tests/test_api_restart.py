"""Tests for POST /api/jobs/{job_id}/restart endpoint."""

from __future__ import annotations

import pytest

from tests.conftest import auth_headers


class TestRestartJob:
    @pytest.mark.asyncio
    async def test_restart_creates_new_job(self, api_client, api_user, p3_project, p3_job):
        _, token = api_user
        # Complete the original job first
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import Job

            job = await session.get(Job, p3_job.id)
            job.status = "completed"
            await session.commit()

        resp = await api_client.post(
            f"/api/jobs/{p3_job.id}/restart",
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["id"] != str(p3_job.id)
        assert data["project_id"] == str(p3_project.id)
        assert data["mode"] == "run"
        assert data["prompt"] == "Test the login flow"
        assert data["status"] == "queued"
        assert data["force_rerun"] is True

    @pytest.mark.asyncio
    async def test_restart_fails_on_running_job(self, api_client, api_user, p3_project, p3_job):
        _, token = api_user
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import Job

            job = await session.get(Job, p3_job.id)
            job.status = "running"
            await session.commit()

        resp = await api_client.post(
            f"/api/jobs/{p3_job.id}/restart",
            headers=auth_headers(token),
        )
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_restart_fails_for_other_users_job(self, api_client, api_admin, p3_job):
        _, admin_token = api_admin
        resp = await api_client.post(
            f"/api/jobs/{p3_job.id}/restart",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_restart_preserves_scope(self, api_client, api_user, p3_project):
        _, token = api_user
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import Job

            job = Job(
                project_id=p3_project.id,
                mode="repair",
                status="failed",
                prompt="fix login",
                scope={"paths": ["tests/login.spec.ts"]},
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = job.id

        resp = await api_client.post(
            f"/api/jobs/{job_id}/restart",
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["mode"] == "repair"
        assert data["scope"] == {"paths": ["tests/login.spec.ts"]}
