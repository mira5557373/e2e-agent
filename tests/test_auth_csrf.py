"""Tests for CSRF token generation and validation (spec §11)."""

from __future__ import annotations

SECRET = "s" * 32


class TestCSRFTokens:
    def test_generate_returns_string(self):
        from e2e_agent.service.auth.csrf import generate_csrf_token

        token = generate_csrf_token(SECRET)
        assert isinstance(token, str)

    def test_token_has_signature(self):
        from e2e_agent.service.auth.csrf import generate_csrf_token

        token = generate_csrf_token(SECRET)
        assert "." in token

    def test_validate_valid_token(self):
        from e2e_agent.service.auth.csrf import generate_csrf_token, validate_csrf_token

        token = generate_csrf_token(SECRET)
        assert validate_csrf_token(token, SECRET) is True

    def test_validate_wrong_secret(self):
        from e2e_agent.service.auth.csrf import generate_csrf_token, validate_csrf_token

        token = generate_csrf_token("a" * 32)
        assert validate_csrf_token(token, "b" * 32) is False

    def test_validate_tampered_token(self):
        from e2e_agent.service.auth.csrf import generate_csrf_token, validate_csrf_token

        token = generate_csrf_token(SECRET)
        parts = token.split(".")
        assert validate_csrf_token(parts[0] + ".tampered", SECRET) is False

    def test_validate_garbage(self):
        from e2e_agent.service.auth.csrf import validate_csrf_token

        assert validate_csrf_token("not-a-token", SECRET) is False
        assert validate_csrf_token("", SECRET) is False

    def test_tokens_unique(self):
        from e2e_agent.service.auth.csrf import generate_csrf_token

        t1 = generate_csrf_token(SECRET)
        t2 = generate_csrf_token(SECRET)
        assert t1 != t2


class TestCSRFMiddleware:
    async def test_get_request_passes_through(self):
        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient

        from e2e_agent.service.auth.csrf import CSRFMiddleware
        from e2e_agent.service.config import ServiceConfig

        app = FastAPI()
        app.state.config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:", secret_key=SECRET
        )
        app.add_middleware(CSRFMiddleware)

        @app.get("/test")
        async def test_get():
            return {"ok": True}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/test")
        assert resp.status_code == 200

    async def test_post_without_csrf_blocked_for_cookie_auth(self):
        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient

        from e2e_agent.service.auth.csrf import CSRFMiddleware
        from e2e_agent.service.config import ServiceConfig

        app = FastAPI()
        app.state.config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:", secret_key=SECRET
        )
        app.add_middleware(CSRFMiddleware)

        @app.post("/test")
        async def test_post():
            return {"ok": True}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/test")
        assert resp.status_code == 403

    async def test_post_with_bearer_bypasses_csrf(self):
        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient

        from e2e_agent.service.auth.csrf import CSRFMiddleware
        from e2e_agent.service.config import ServiceConfig

        app = FastAPI()
        app.state.config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:", secret_key=SECRET
        )
        app.add_middleware(CSRFMiddleware)

        @app.post("/test")
        async def test_post():
            return {"ok": True}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/test", headers={"Authorization": "Bearer some-token"})
        assert resp.status_code == 200
