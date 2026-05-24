"""Tests for template CRUD endpoints (spec §10.9)."""

from __future__ import annotations

import pytest

from tests.conftest import auth_headers


class TestTemplateCreate:
    @pytest.mark.asyncio
    async def test_create_template(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "My Next.js Template",
                "git_url": "https://github.com/example/repo",
                "base_url": "http://localhost:3000",
                "runner_mode": "managed",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "My Next.js Template"
        assert data["git_url"] == "https://github.com/example/repo"
        assert data["base_url"] == "http://localhost:3000"
        assert data["runner_mode"] == "managed"
        assert "id" in data

    @pytest.mark.asyncio
    async def test_create_template_validates_runner_mode(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "Bad",
                "git_url": "https://github.com/example/repo",
                "base_url": "http://localhost:3000",
                "runner_mode": "invalid",
            },
        )
        assert resp.status_code == 422


class TestTemplateList:
    @pytest.mark.asyncio
    async def test_list_empty(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.get(
            "/api/templates",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["templates"] == []

    @pytest.mark.asyncio
    async def test_list_returns_own_templates(self, api_client, api_user):
        _, token = api_user
        await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "Template A",
                "git_url": "https://github.com/a/repo",
                "base_url": "http://localhost:3000",
            },
        )
        await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "Template B",
                "git_url": "https://github.com/b/repo",
                "base_url": "http://localhost:4000",
            },
        )
        resp = await api_client.get(
            "/api/templates",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["templates"]) == 2

    @pytest.mark.asyncio
    async def test_list_does_not_return_other_users(self, api_client, api_user, api_admin):
        _, user_token = api_user
        _, admin_token = api_admin
        await api_client.post(
            "/api/templates",
            headers=auth_headers(user_token),
            json={
                "name": "User Template",
                "git_url": "https://github.com/user/repo",
                "base_url": "http://localhost:3000",
            },
        )
        resp = await api_client.get(
            "/api/templates",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 200
        assert resp.json()["templates"] == []


class TestTemplateDelete:
    @pytest.mark.asyncio
    async def test_delete_own_template(self, api_client, api_user):
        _, token = api_user
        create_resp = await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "To Delete",
                "git_url": "https://github.com/x/repo",
                "base_url": "http://localhost:3000",
            },
        )
        tid = create_resp.json()["id"]
        del_resp = await api_client.delete(
            f"/api/templates/{tid}",
            headers=auth_headers(token),
        )
        assert del_resp.status_code == 200
        assert del_resp.json()["status"] == "deleted"

        list_resp = await api_client.get(
            "/api/templates",
            headers=auth_headers(token),
        )
        assert list_resp.json()["templates"] == []

    @pytest.mark.asyncio
    async def test_delete_other_users_template_404(self, api_client, api_user, api_admin):
        _, user_token = api_user
        _, admin_token = api_admin
        create_resp = await api_client.post(
            "/api/templates",
            headers=auth_headers(user_token),
            json={
                "name": "Mine",
                "git_url": "https://github.com/x/repo",
                "base_url": "http://localhost:3000",
            },
        )
        tid = create_resp.json()["id"]
        resp = await api_client.delete(
            f"/api/templates/{tid}",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 404


class TestTemplateCreateProject:
    @pytest.mark.asyncio
    async def test_create_project_from_template(self, api_client, api_user):
        _, token = api_user
        create_resp = await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "Starter",
                "git_url": "https://github.com/tpl/repo",
                "base_url": "http://localhost:5000",
                "runner_mode": "managed",
            },
        )
        tid = create_resp.json()["id"]
        resp = await api_client.post(
            f"/api/templates/{tid}/create-project",
            headers=auth_headers(token),
            json={"pat": "ghp_test_token"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["git_url"] == "https://github.com/tpl/repo"
        assert data["base_url"] == "http://localhost:5000"
        assert data["runner_mode"] == "managed"
