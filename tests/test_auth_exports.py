"""Tests for auth package exports and wiring completeness."""

from __future__ import annotations


class TestAuthExports:
    EXPECTED_SYMBOLS = {
        "ACCESS_TOKEN_EXPIRE_MINUTES",
        "CSRFMiddleware",
        "DEFAULT_RULES",
        "FALLBACK_RULE",
        "MAX_AGE_DAYS",
        "PATScope",
        "PATVault",
        "RateLimiter",
        "RateLimitMiddleware",
        "RateLimitRule",
        "RotationStatus",
        "TokenPayload",
        "WARNING_DAYS",
        "WS_TOKEN_EXPIRE_MINUTES",
        "build_sandbox_env",
        "check_pat_age",
        "check_scope",
        "create_access_token",
        "create_ws_token",
        "decode_token",
        "decrypt_project_pat",
        "generate_csrf_token",
        "get_current_user",
        "hash_password",
        "log_action",
        "match_rule",
        "require_active_user",
        "require_admin",
        "validate_csrf_token",
        "validate_scopes",
        "verify_password",
        "ws_authenticate",
    }

    def test_all_symbols_in_all(self):
        import e2e_agent.service.auth as auth

        assert set(auth.__all__) == self.EXPECTED_SYMBOLS

    def test_all_symbols_importable(self):
        import e2e_agent.service.auth as auth

        for name in self.EXPECTED_SYMBOLS:
            assert hasattr(auth, name), f"missing: {name}"

    def test_no_extra_symbols_in_all(self):
        import e2e_agent.service.auth as auth

        extra = set(auth.__all__) - self.EXPECTED_SYMBOLS
        assert extra == set(), f"unexpected exports: {extra}"


class TestServiceReExports:
    def test_pat_vault_importable_from_service(self):
        from e2e_agent.service import PATVault

        assert PATVault is not None

    def test_pat_scope_importable_from_service(self):
        from e2e_agent.service import PATScope

        assert PATScope is not None


class TestAppMiddlewareWiring:
    async def test_health_with_auth_middleware(self):
        from unittest.mock import MagicMock

        from httpx import ASGITransport, AsyncClient

        from e2e_agent.service.app import create_app
        from e2e_agent.service.config import ServiceConfig

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
        )
        app = create_app(config)
        app.state.redis = MagicMock()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health")
        assert resp.status_code == 200
