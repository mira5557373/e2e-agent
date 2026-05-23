# tests/test_api_deps.py
"""Tests for API test fixtures."""

from __future__ import annotations


class TestApiFixtures:
    async def test_api_app_has_engine(self, api_app):
        assert api_app.state.engine is not None

    async def test_api_client_can_reach_health(self, api_client):
        resp = await api_client.get("/health")
        assert resp.status_code == 200

    async def test_api_user_has_token(self, api_user):
        user, token = api_user
        assert user.email == "test@example.com"
        assert isinstance(token, str)

    async def test_auth_headers_has_bearer(self):
        from tests.conftest import auth_headers

        headers = auth_headers("tok123")
        assert headers["Authorization"] == "Bearer tok123"
