"""Tests for project/job list+detail read endpoints."""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def client(api_app):
    async with AsyncClient(
        transport=ASGITransport(app=api_app), base_url="http://test"
    ) as ac:
        yield ac


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


class TestProjectList:
    async def test_empty_list(self, client, api_user):
        user, token = api_user
        resp = await client.get("/api/projects", headers=_auth(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["projects"] == []
        assert data["total"] == 0

    async def test_lists_own_projects(self, client, api_user):
        user, token = api_user
        await client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/test/repo",
                "pat": "ghp_test123456",
                "base_url": "http://localhost:3000",
            },
            headers=_auth(token),
        )
        resp = await client.get("/api/projects", headers=_auth(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["projects"][0]["git_url"] == "https://github.com/test/repo"

    async def test_does_not_list_other_users_projects(self, client, api_user, api_admin):
        _, user_token = api_user
        _, admin_token = api_admin
        await client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/admin/repo",
                "pat": "ghp_admin123456",
                "base_url": "http://localhost:3000",
            },
            headers=_auth(admin_token),
        )
        resp = await client.get("/api/projects", headers=_auth(user_token))
        assert resp.json()["total"] == 0


class TestProjectDetail:
    async def test_get_own_project(self, client, api_user):
        _, token = api_user
        create = await client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/test/detail",
                "pat": "ghp_det123456",
                "base_url": "http://localhost:3000",
            },
            headers=_auth(token),
        )
        pid = create.json()["id"]
        resp = await client.get(f"/api/projects/{pid}", headers=_auth(token))
        assert resp.status_code == 200
        assert resp.json()["git_url"] == "https://github.com/test/detail"

    async def test_404_on_missing_project(self, client, api_user):
        _, token = api_user
        resp = await client.get(f"/api/projects/{uuid.uuid4()}", headers=_auth(token))
        assert resp.status_code == 404

    async def test_404_on_other_users_project(self, client, api_user, api_admin):
        _, admin_token = api_admin
        _, user_token = api_user
        create = await client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/admin/private",
                "pat": "ghp_priv123456",
                "base_url": "http://localhost:3000",
            },
            headers=_auth(admin_token),
        )
        pid = create.json()["id"]
        resp = await client.get(f"/api/projects/{pid}", headers=_auth(user_token))
        assert resp.status_code == 404


class TestProjectJobs:
    async def test_list_project_jobs(self, client, api_user):
        _, token = api_user
        create = await client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/test/jobs",
                "pat": "ghp_jobs123456",
                "base_url": "http://localhost:3000",
            },
            headers=_auth(token),
        )
        pid = create.json()["id"]
        resp = await client.get(f"/api/projects/{pid}/jobs", headers=_auth(token))
        assert resp.status_code == 200
        assert resp.json()["jobs"] == []
        assert resp.json()["total"] == 0

    async def test_404_on_missing_project_jobs(self, client, api_user):
        _, token = api_user
        resp = await client.get(
            f"/api/projects/{uuid.uuid4()}/jobs", headers=_auth(token)
        )
        assert resp.status_code == 404
