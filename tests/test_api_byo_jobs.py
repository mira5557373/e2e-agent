# tests/test_api_byo_jobs.py
"""Tests for BYO-specific job creation (spec §9.6 — signing key generation)."""

from __future__ import annotations

import uuid

import pytest

from e2e_agent.service.models import PAT, Job, Project


@pytest.fixture
async def byo_project(api_app, api_user):
    """Create a project with runner_mode=byo."""
    user, token = api_user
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
        ct, kid = vault.encrypt("ghp_test_pat")
        pat = PAT(
            user_id=user.id,
            project_id=project.id,
            ciphertext=ct,
            key_id=kid,
        )
        session.add(pat)
        await session.commit()
        await session.refresh(project)
    return project, token


@pytest.fixture
async def managed_project(api_app, api_user):
    """Create a project with runner_mode=managed."""
    user, token = api_user
    async with api_app.state.session_factory() as session:
        project = Project(
            user_id=user.id,
            git_url="https://github.com/acme/other.git",
            base_url="https://other.example.com",
            runner_mode="managed",
        )
        session.add(project)
        await session.flush()
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(api_app.state.config.secret_key)
        ct, kid = vault.encrypt("ghp_managed_pat")
        pat = PAT(
            user_id=user.id,
            project_id=project.id,
            ciphertext=ct,
            key_id=kid,
        )
        session.add(pat)
        await session.commit()
        await session.refresh(project)
    return project, token


class TestByoJobCreation:
    @pytest.mark.asyncio
    async def test_byo_job_gets_signing_key(self, api_app, api_client, byo_project):
        project, token = byo_project
        from tests.conftest import auth_headers

        resp = await api_client.post(
            f"/api/projects/{project.id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        job_id = resp.json()["id"]
        async with api_app.state.session_factory() as session:
            job = await session.get(Job, uuid.UUID(job_id))
            assert job is not None
            assert job.feedback_signing_key is not None
            assert len(job.feedback_signing_key) == 64

    @pytest.mark.asyncio
    async def test_managed_job_no_signing_key(self, api_app, api_client, managed_project):
        project, token = managed_project
        from tests.conftest import auth_headers

        resp = await api_client.post(
            f"/api/projects/{project.id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        job_id = resp.json()["id"]
        async with api_app.state.session_factory() as session:
            job = await session.get(Job, uuid.UUID(job_id))
            assert job is not None
            assert job.feedback_signing_key is None
