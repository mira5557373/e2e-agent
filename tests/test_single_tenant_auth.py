"""Tests for single-tenant auth mode (spec §9.8)."""

from __future__ import annotations

import pytest


class TestEnsureSingleTenantUser:
    @pytest.mark.asyncio
    async def test_creates_user_if_missing(self, api_app):
        from e2e_agent.service.auth.single_tenant import ensure_single_tenant_user

        async with api_app.state.session_factory() as session:
            user = await ensure_single_tenant_user(session)
            assert user.email == "admin@localhost"
            assert user.is_admin is True
            assert user.status == "active"

    @pytest.mark.asyncio
    async def test_returns_existing_user(self, api_app):
        from e2e_agent.service.auth.single_tenant import ensure_single_tenant_user

        async with api_app.state.session_factory() as session:
            u1 = await ensure_single_tenant_user(session)
        async with api_app.state.session_factory() as session:
            u2 = await ensure_single_tenant_user(session)
        assert u1.id == u2.id


class TestValidateSingleTenantToken:
    def test_valid_token(self):
        from e2e_agent.service.auth.single_tenant import validate_single_tenant_token

        assert validate_single_tenant_token("my-secret-token", "my-secret-token") is True

    def test_invalid_token(self):
        from e2e_agent.service.auth.single_tenant import validate_single_tenant_token

        assert validate_single_tenant_token("wrong-token", "my-secret-token") is False

    def test_empty_token(self):
        from e2e_agent.service.auth.single_tenant import validate_single_tenant_token

        assert validate_single_tenant_token("", "my-secret-token") is False


class TestSingleTenantApiAccess:
    @pytest.mark.asyncio
    async def test_single_tenant_token_grants_access(self):
        from httpx import ASGITransport, AsyncClient

        from e2e_agent.service.app import create_app
        from e2e_agent.service.auth.single_tenant import ensure_single_tenant_user
        from e2e_agent.service.config import ServiceConfig
        from e2e_agent.service.database import Base, create_engine_from_url, create_session_factory
        from tests.conftest import FakeRedis

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
            single_tenant=True,
            single_tenant_token="st-test-token-123",
        )
        app = create_app(config)
        engine = create_engine_from_url(config.database_url, echo=False)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.redis = FakeRedis()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with app.state.session_factory() as session:
            await ensure_single_tenant_user(session)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                "/api/projects",
                headers={"Authorization": "Bearer st-test-token-123"},
            )
            assert resp.status_code == 200

        await engine.dispose()

    @pytest.mark.asyncio
    async def test_wrong_single_tenant_token_rejected(self):
        from httpx import ASGITransport, AsyncClient

        from e2e_agent.service.app import create_app
        from e2e_agent.service.config import ServiceConfig
        from e2e_agent.service.database import Base, create_engine_from_url, create_session_factory
        from tests.conftest import FakeRedis

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
            single_tenant=True,
            single_tenant_token="st-test-token-123",
        )
        app = create_app(config)
        engine = create_engine_from_url(config.database_url, echo=False)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.redis = FakeRedis()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                "/api/projects",
                headers={"Authorization": "Bearer wrong-token"},
            )
            assert resp.status_code == 401

        await engine.dispose()
