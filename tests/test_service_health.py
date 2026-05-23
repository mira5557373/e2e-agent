"""Tests for health and readiness endpoints."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from e2e_agent.service.app import create_app
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import Base, create_session_factory


@pytest.fixture
async def health_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def health_app(health_engine):
    config = ServiceConfig(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="health-test-secret-key-32-chars!!",
    )
    app = create_app(config)
    app.state.engine = health_engine
    app.state.session_factory = create_session_factory(health_engine)
    return app


@pytest.fixture
async def health_client(health_app):
    transport = httpx.ASGITransport(app=health_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


class TestHealthEndpoint:
    async def test_health_ok(self, health_client):
        resp = await health_client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    async def test_health_no_db_required(self, health_client):
        resp = await health_client.get("/health")
        assert resp.status_code == 200


class TestReadyEndpoint:
    async def test_ready_ok(self, health_client):
        resp = await health_client.get("/ready")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ready"

    async def test_ready_checks_db(self, health_client):
        resp = await health_client.get("/ready")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ready"
