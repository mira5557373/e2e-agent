"""Tests for error handlers and request ID middleware."""

from __future__ import annotations

import httpx
import pytest
from fastapi import APIRouter, FastAPI, Request

from e2e_agent.exceptions import ConfigError, E2eAgentError, ServiceError
from e2e_agent.service.errors import register_error_handlers
from e2e_agent.service.middleware import RequestIDMiddleware


def _make_app_with_error_routes() -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)
    router = APIRouter()

    @router.get("/raise-service-error")
    async def raise_service_error():
        raise ServiceError("not found", status_code=404)

    @router.get("/raise-config-error")
    async def raise_config_error():
        raise ConfigError("bad config")

    @router.get("/raise-base-error")
    async def raise_base_error():
        raise E2eAgentError("generic agent error")

    @router.get("/raise-validation-error")
    async def raise_validation_error():
        from pydantic import BaseModel

        class M(BaseModel):
            x: int

        M.model_validate({"x": "not-an-int"})

    app.include_router(router)
    return app


@pytest.fixture
async def error_client():
    app = _make_app_with_error_routes()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


class TestServiceErrorHandler:
    async def test_service_error_status_code(self, error_client):
        resp = await error_client.get("/raise-service-error")
        assert resp.status_code == 404

    async def test_service_error_body(self, error_client):
        resp = await error_client.get("/raise-service-error")
        body = resp.json()
        assert body["error"] == "not found"
        assert body["type"] == "ServiceError"

    async def test_config_error_422(self, error_client):
        resp = await error_client.get("/raise-config-error")
        assert resp.status_code == 422
        assert resp.json()["type"] == "ConfigError"

    async def test_base_error_500(self, error_client):
        resp = await error_client.get("/raise-base-error")
        assert resp.status_code == 500
        assert resp.json()["type"] == "E2eAgentError"

    async def test_validation_error_422(self, error_client):
        resp = await error_client.get("/raise-validation-error")
        assert resp.status_code == 422


def _make_echo_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)

    @app.get("/echo-request-id")
    async def echo(request: Request):
        return {"request_id": request.state.request_id}

    return app


@pytest.fixture
async def middleware_client():
    transport = httpx.ASGITransport(app=_make_echo_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


class TestRequestIDMiddleware:
    async def test_generates_request_id(self, middleware_client):
        resp = await middleware_client.get("/echo-request-id")
        assert resp.status_code == 200
        assert "X-Request-ID" in resp.headers
        assert len(resp.headers["X-Request-ID"]) > 0

    async def test_preserves_provided_request_id(self, middleware_client):
        resp = await middleware_client.get(
            "/echo-request-id", headers={"X-Request-ID": "my-custom-id"}
        )
        assert resp.headers["X-Request-ID"] == "my-custom-id"
        assert resp.json()["request_id"] == "my-custom-id"

    async def test_request_id_on_state(self, middleware_client):
        resp = await middleware_client.get("/echo-request-id")
        body = resp.json()
        assert body["request_id"] == resp.headers["X-Request-ID"]
