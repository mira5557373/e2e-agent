# tests/test_api_projects.py
"""Tests for project and job creation endpoints (spec §9.2)."""

from __future__ import annotations

from tests.conftest import auth_headers


class TestCreateProject:
    async def test_creates_project(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/user/repo",
                "pat": "ghp_test123",
                "base_url": "https://app.example.com",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["git_url"] == "https://github.com/user/repo"
        assert data["runner_mode"] == "managed"
        assert "id" in data

    async def test_idempotent_same_git_url(self, api_client, api_user):
        _, token = api_user
        body = {
            "git_url": "https://github.com/user/repo",
            "pat": "ghp_test123",
            "base_url": "https://app.example.com",
        }
        resp1 = await api_client.post("/projects", json=body, headers=auth_headers(token))
        resp2 = await api_client.post("/projects", json=body, headers=auth_headers(token))
        assert resp1.status_code == 201
        assert resp2.status_code == 201
        assert resp1.json()["id"] == resp2.json()["id"]

    async def test_rejects_invalid_base_url(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/user/repo",
                "pat": "ghp_test123",
                "base_url": "ftp://bad",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 422

    async def test_rejects_unauthenticated(self, api_client):
        resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/user/repo",
                "pat": "ghp_test123",
                "base_url": "https://app.example.com",
            },
        )
        assert resp.status_code in (401, 403)

    async def test_encrypts_pat(self, api_app, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/user/enc",
                "pat": "ghp_secret_pat",
                "base_url": "https://app.example.com",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        project_id = resp.json()["id"]
        import uuid

        from sqlalchemy import select

        from e2e_agent.service.models import PAT

        async with api_app.state.session_factory() as session:
            stmt = select(PAT).where(PAT.project_id == uuid.UUID(project_id))
            result = await session.execute(stmt)
            pat_row = result.scalar_one()
            assert pat_row.ciphertext != "ghp_secret_pat"
            assert pat_row.key_id == "v1"
