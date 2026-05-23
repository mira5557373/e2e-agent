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
