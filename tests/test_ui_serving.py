"""Tests for static frontend serving from FastAPI."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def app_with_static(api_app, tmp_path):
    """Create a fake frontend dist dir and configure the app to serve it."""
    dist = tmp_path / "dist"
    dist.mkdir()
    index = dist / "index.html"
    index.write_text("<!doctype html><html><body>e2e-agent UI</body></html>")
    assets = dist / "assets"
    assets.mkdir()
    js = assets / "main.js"
    js.write_text("console.log('ok');")

    api_app.state.config.frontend_dist_dir = str(dist)

    from e2e_agent.service.static import mount_frontend

    mount_frontend(api_app)
    return api_app


class TestStaticServing:
    async def test_root_serves_index_html(self, app_with_static):
        async with AsyncClient(
            transport=ASGITransport(app=app_with_static), base_url="http://test"
        ) as client:
            resp = await client.get("/")
            assert resp.status_code == 200
            assert "e2e-agent UI" in resp.text

    async def test_spa_fallback_for_client_routes(self, app_with_static):
        async with AsyncClient(
            transport=ASGITransport(app=app_with_static), base_url="http://test"
        ) as client:
            resp = await client.get("/projects/some-uuid")
            assert resp.status_code == 200
            assert "e2e-agent UI" in resp.text

    async def test_static_asset(self, app_with_static):
        async with AsyncClient(
            transport=ASGITransport(app=app_with_static), base_url="http://test"
        ) as client:
            resp = await client.get("/assets/main.js")
            assert resp.status_code == 200
            assert "console.log" in resp.text

    async def test_path_traversal_blocked(self, app_with_static, tmp_path):
        secret = tmp_path / "secret.txt"
        secret.write_text("should-not-serve")
        async with AsyncClient(
            transport=ASGITransport(app=app_with_static), base_url="http://test"
        ) as client:
            resp = await client.get("/../secret.txt")
            assert resp.status_code == 200
            assert "e2e-agent UI" in resp.text
            assert "should-not-serve" not in resp.text

    async def test_api_routes_still_work(self, app_with_static, api_user):
        _, token = api_user
        async with AsyncClient(
            transport=ASGITransport(app=app_with_static), base_url="http://test"
        ) as client:
            resp = await client.get("/api/me/quotas", headers={"Authorization": f"Bearer {token}"})
            assert resp.status_code == 200
