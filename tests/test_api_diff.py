"""Tests for GET /api/jobs/{job_id}/diff endpoint."""

from __future__ import annotations

import uuid

import pytest

from e2e_agent.service.models import ArtifactMeta, Job, Project
from tests.conftest import auth_headers


class TestDiffEndpoint:
    @pytest.mark.asyncio
    async def test_404_when_no_diff(self, api_app, api_client, api_user):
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
        resp = await api_client.get(f"/api/jobs/{job_id}/diff", headers=auth_headers(token))
        assert resp.status_code == 404
        assert "no diff available" in resp.json()["detail"]

    @pytest.mark.asyncio
    async def test_returns_diff_from_artifact(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(user_id=user.id, git_url="https://g.com/r", base_url="https://a.test")
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id, mode="repair", status="completed", prompt="fix login test"
            )
            session.add(job)
            await session.flush()
            art = ArtifactMeta(
                id=uuid.uuid4(),
                job_id=job.id,
                kind="diff_content",
                s3_key=f"jobs/{job.id}/diff.json",
                sha256="abc",
                size_bytes=100,
                content_type="application/json",
            )
            session.add(art)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.get(f"/api/jobs/{job_id}/diff", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["path"] is not None
        assert data["is_repair"] is True

    @pytest.mark.asyncio
    async def test_404_for_other_users_job(self, api_client, api_user):
        _, token = api_user
        fake_id = str(uuid.uuid4())
        resp = await api_client.get(f"/api/jobs/{fake_id}/diff", headers=auth_headers(token))
        assert resp.status_code == 404
