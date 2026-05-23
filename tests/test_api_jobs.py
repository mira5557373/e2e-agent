# tests/test_api_jobs.py
"""Tests for job endpoints (spec §9.2)."""

from __future__ import annotations

import uuid

from e2e_agent.service.models import Job, Project
from tests.conftest import auth_headers


class TestGetJob:
    async def test_returns_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", prompt="test it")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.get(f"/jobs/{job_id}", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["mode"] == "run"
        assert data["prompt"] == "test it"
        assert data["status"] == "queued"

    async def test_returns_404_for_missing_job(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.get(
            f"/jobs/{uuid.uuid4()}",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_returns_404_for_other_users_job(self, api_app, api_client, api_user):
        _, token = api_user
        other_user_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=other_user_id,
                git_url="https://g.com/x",
                base_url="https://x.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.get(f"/jobs/{job_id}", headers=auth_headers(token))
        assert resp.status_code == 404

    async def test_rejects_unauthenticated(self, api_client):
        resp = await api_client.get(f"/jobs/{uuid.uuid4()}")
        assert resp.status_code in (401, 403)
