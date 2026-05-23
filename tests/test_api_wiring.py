# tests/test_api_wiring.py
"""Tests for router wiring into the FastAPI app."""

from __future__ import annotations

from e2e_agent.service.app import create_app
from e2e_agent.service.config import ServiceConfig


def _test_config() -> ServiceConfig:
    return ServiceConfig(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="test-secret-key-for-wiring-tests!",
    )


class TestRouterWiring:
    def test_all_spec_paths_registered(self):
        app = create_app(_test_config())
        paths = {route.path for route in app.routes}
        assert "/api/projects" in paths
        assert "/api/projects/{project_id}/jobs" in paths
        assert "/api/jobs/{job_id}" in paths
        assert "/api/jobs/{job_id}/events" in paths
        assert "/api/jobs/{job_id}/cancel" in paths
        assert "/api/jobs/{job_id}/resume" in paths
        assert "/api/jobs/{job_id}/pr" in paths
        assert "/api/jobs/{job_id}/feedback" in paths
        assert "/api/jobs/{job_id}/artifacts/{name}" in paths
        assert "/api/jobs/{job_id}/stream" in paths
        assert "/api/admin/jobs/{job_id}" in paths
        assert "/api/admin/jobs/{job_id}/kill" in paths

    def test_openapi_contains_endpoints(self):
        app = create_app(_test_config())
        schema = app.openapi()
        assert "/api/projects" in schema["paths"]
        assert "/api/jobs/{job_id}" in schema["paths"]
        assert "/api/admin/jobs/{job_id}" in schema["paths"]

    def test_health_routes_still_registered(self):
        app = create_app(_test_config())
        paths = {route.path for route in app.routes}
        assert "/health" in paths
        assert "/ready" in paths
