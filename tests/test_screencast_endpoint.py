"""Tests for screencast control endpoint."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from e2e_agent.service.auth.deps import require_active_user
from e2e_agent.service.deps import get_db, get_redis
from e2e_agent.service.routers.screencast import screencast_router


@pytest.fixture
def mock_user():
    user = MagicMock()
    user.id = "00000000-0000-0000-0000-000000000099"
    return user


@pytest.fixture
def mock_redis():
    redis = AsyncMock()
    redis.set = AsyncMock()
    return redis


@pytest.fixture
def app(mock_user, mock_redis):
    """FastAPI app with dependency overrides for isolated testing."""
    app = FastAPI()
    app.include_router(screencast_router, prefix="/api")

    async def override_user():
        return mock_user

    async def override_db():
        yield AsyncMock()

    async def override_redis():
        return mock_redis

    app.dependency_overrides[require_active_user] = override_user
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_redis] = override_redis

    return app


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


class TestScreencastEndpoint:
    async def test_set_config_writes_to_redis(self, client, mock_redis):
        """POST /api/jobs/{job_id}/screencast writes config to Redis."""
        with patch(
            "e2e_agent.service.routers.screencast.load_user_job",
            new_callable=AsyncMock,
        ) as mock_load:
            mock_load.return_value = (MagicMock(), MagicMock())
            resp = await client.post(
                "/api/jobs/00000000-0000-0000-0000-000000000001/screencast",
                json={"fps_level": "medium", "viewport": "mobile"},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "applied"
        mock_redis.set.assert_called_once()
        key, value = mock_redis.set.call_args.args[:2]
        assert "00000000-0000-0000-0000-000000000001" in key
        parsed = json.loads(value)
        assert parsed["fps_level"] == "medium"
        assert parsed["viewport"] == "mobile"

    async def test_invalid_fps_level_returns_422(self, client):
        """Invalid fps_level values are rejected."""
        resp = await client.post(
            "/api/jobs/00000000-0000-0000-0000-000000000001/screencast",
            json={"fps_level": "invalid", "viewport": "desktop"},
        )
        assert resp.status_code == 422

    async def test_invalid_viewport_returns_422(self, client):
        """Invalid viewport values are rejected."""
        resp = await client.post(
            "/api/jobs/00000000-0000-0000-0000-000000000001/screencast",
            json={"fps_level": "high", "viewport": "tablet"},
        )
        assert resp.status_code == 422
