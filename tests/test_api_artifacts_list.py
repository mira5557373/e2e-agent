"""Tests for GET /api/jobs/{job_id}/artifacts listing endpoint."""

from __future__ import annotations

import uuid

import pytest

from e2e_agent.service.models import ArtifactMeta, Job, Project
from tests.conftest import auth_headers


class TestArtifactsList:
    @pytest.mark.asyncio
    async def test_empty_artifacts(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(user_id=user.id, git_url="https://g.com/r", base_url="https://a.test")
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed", prompt="test")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.get(f"/api/jobs/{job_id}/artifacts", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["artifacts"] == []

    @pytest.mark.asyncio
    async def test_lists_artifacts(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(user_id=user.id, git_url="https://g.com/r", base_url="https://a.test")
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed", prompt="test")
            session.add(job)
            await session.flush()
            art = ArtifactMeta(
                id=uuid.uuid4(),
                job_id=job.id,
                kind="trace",
                s3_key="jobs/123/trace.zip",
                sha256="abc123",
                size_bytes=1024,
                content_type="application/zip",
            )
            session.add(art)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.get(f"/api/jobs/{job_id}/artifacts", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["artifacts"]) == 1
        assert data["artifacts"][0]["kind"] == "trace"
        assert data["artifacts"][0]["size_bytes"] == 1024
        assert "url" in data["artifacts"][0]

    @pytest.mark.asyncio
    async def test_404_for_other_users_job(self, api_client, api_user):
        _, token = api_user
        fake_id = str(uuid.uuid4())
        resp = await api_client.get(f"/api/jobs/{fake_id}/artifacts", headers=auth_headers(token))
        assert resp.status_code == 404
