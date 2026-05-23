"""Tests for FastAPI app factory and lifespan."""

from __future__ import annotations

import pytest
from fastapi import FastAPI

from e2e_agent.service.app import _create_app_from_env, _lifespan, create_app
from e2e_agent.service.config import ServiceConfig


def _test_config() -> ServiceConfig:
    return ServiceConfig(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="test-secret-key-for-unit-tests-only!",
    )


class TestCreateApp:
    def test_returns_fastapi_instance(self):
        app = create_app(_test_config())
        assert isinstance(app, FastAPI)

    def test_app_title(self):
        app = create_app(_test_config())
        assert app.title == "e2e-agent-service"

    def test_config_stored_on_state(self):
        config = _test_config()
        app = create_app(config)
        assert app.state.config is config

    def test_health_routes_registered(self):
        app = create_app(_test_config())
        paths = {route.path for route in app.routes}
        assert "/health" in paths
        assert "/ready" in paths

    def test_openapi_schema_generated(self):
        app = create_app(_test_config())
        schema = app.openapi()
        assert "/health" in schema["paths"]
        assert "/ready" in schema["paths"]


class TestCreateAppFromEnv:
    def test_creates_app_from_env(self, monkeypatch):
        monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
        monkeypatch.setenv("SECRET_KEY", "a" * 32)
        app = _create_app_from_env()
        assert isinstance(app, FastAPI)
        assert app.state.config.database_url == "sqlite+aiosqlite:///:memory:"

    def test_raises_without_database_url(self, monkeypatch):
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.setenv("SECRET_KEY", "a" * 32)
        with pytest.raises(KeyError):
            _create_app_from_env()

    def test_raises_without_secret_key(self, monkeypatch):
        monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
        monkeypatch.delenv("SECRET_KEY", raising=False)
        with pytest.raises(KeyError):
            _create_app_from_env()


class TestLifespanRedis:
    async def test_redis_created_during_lifespan(self):
        config = _test_config()
        app = create_app(config)
        async with _lifespan(app):
            assert hasattr(app.state, "redis")
            assert app.state.redis is not None

    async def test_redis_closed_after_lifespan(self):
        config = _test_config()
        app = create_app(config)
        async with _lifespan(app):
            redis = app.state.redis
        assert len(redis.connection_pool._in_use_connections) == 0
