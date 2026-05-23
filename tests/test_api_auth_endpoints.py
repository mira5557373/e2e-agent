"""Tests for auth register/login endpoints."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def client(api_app):
    async with AsyncClient(
        transport=ASGITransport(app=api_app), base_url="http://test"
    ) as ac:
        yield ac


class TestRegister:
    async def test_register_success(self, client):
        resp = await client.post(
            "/api/auth/register",
            json={"email": "new@example.com", "password": "securepassword123"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "token" in data
        assert data["user"]["email"] == "new@example.com"
        assert "id" in data["user"]

    async def test_register_duplicate_email(self, client):
        await client.post(
            "/api/auth/register",
            json={"email": "dup@example.com", "password": "securepassword123"},
        )
        resp = await client.post(
            "/api/auth/register",
            json={"email": "dup@example.com", "password": "otherpassword123"},
        )
        assert resp.status_code == 409

    async def test_register_short_password(self, client):
        resp = await client.post(
            "/api/auth/register",
            json={"email": "a@b.com", "password": "short"},
        )
        assert resp.status_code == 422

    async def test_register_invalid_email(self, client):
        resp = await client.post(
            "/api/auth/register",
            json={"email": "not-an-email", "password": "securepassword123"},
        )
        assert resp.status_code == 422


class TestLogin:
    async def test_login_success(self, client):
        await client.post(
            "/api/auth/register",
            json={"email": "login@example.com", "password": "securepassword123"},
        )
        resp = await client.post(
            "/api/auth/login",
            json={"email": "login@example.com", "password": "securepassword123"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "token" in data
        assert data["user"]["email"] == "login@example.com"

    async def test_login_wrong_password(self, client):
        await client.post(
            "/api/auth/register",
            json={"email": "wrong@example.com", "password": "securepassword123"},
        )
        resp = await client.post(
            "/api/auth/login",
            json={"email": "wrong@example.com", "password": "badpassword"},
        )
        assert resp.status_code == 401

    async def test_login_nonexistent_user(self, client):
        resp = await client.post(
            "/api/auth/login",
            json={"email": "ghost@example.com", "password": "securepassword123"},
        )
        assert resp.status_code == 401

    async def test_login_token_works_for_api(self, client):
        await client.post(
            "/api/auth/register",
            json={"email": "works@example.com", "password": "securepassword123"},
        )
        login = await client.post(
            "/api/auth/login",
            json={"email": "works@example.com", "password": "securepassword123"},
        )
        token = login.json()["token"]
        resp = await client.get(
            "/api/me/quotas", headers={"Authorization": f"Bearer {token}"}
        )
        assert resp.status_code == 200
