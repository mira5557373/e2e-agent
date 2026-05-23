"""P3 Integration: error propagation across service components.

Validates graceful failure handling across API, workers, and sandbox.
"""

import pytest
from httpx import AsyncClient

from e2e_agent.events import EventBus
from e2e_agent.exceptions import SandboxLifecycleError
from e2e_agent.policies import RedactionPolicy, Redactor
from e2e_agent.service.orchestrator import (
    ExecResult,
    SandboxConfig,
    SandboxLifecycle,
    StubSandboxBackend,
)
from e2e_agent.service.workers.lifecycle import (
    mark_failed,
    mark_job_crashed,
    mark_running,
)
from tests.conftest import auth_headers


class TestWorkerFailurePropagation:
    async def test_failed_job_visible_via_api(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_job,
    ):
        _, token = api_user
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
        async with api_app.state.session_factory() as session:
            await mark_failed(session, job_id)

        resp = await api_client.get(
            f"/api/jobs/{job_id}",
            headers=auth_headers(token),
        )
        assert resp.json()["status"] == "failed"
        assert resp.json()["completed_at"] is not None

    async def test_crashed_job_marked_failed(self, api_app, p3_job):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
        async with api_app.state.session_factory() as session:
            result = await mark_job_crashed(session, job_id)
            await session.commit()
        assert result is True


class TestAPIValidationErrors:
    async def test_invalid_runner_mode_returns_422(
        self,
        api_client: AsyncClient,
        api_user,
    ):
        _, token = api_user
        resp = await api_client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/org/repo",
                "pat": "ghp_testtoken123456789012345678901234567890",
                "base_url": "http://localhost:3000",
                "runner_mode": "invalid_mode",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 422

    async def test_missing_project_returns_404(
        self,
        api_client: AsyncClient,
        api_user,
    ):
        _, token = api_user
        resp = await api_client.get(
            "/api/projects/00000000-0000-0000-0000-000000000000",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_missing_job_returns_404(
        self,
        api_client: AsyncClient,
        api_user,
    ):
        _, token = api_user
        resp = await api_client.get(
            "/api/jobs/00000000-0000-0000-0000-000000000000",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404


class TestSandboxErrorPropagation:
    async def test_clone_failure_teardown(self):
        backend = StubSandboxBackend()
        backend.set_exec_result(
            "git",
            ExecResult(
                exit_code=128,
                stdout="",
                stderr="fatal: repo not found",
                duration_ms=100,
            ),
        )
        config = SandboxConfig()
        lifecycle = SandboxLifecycle(backend=backend, config=config)
        bus = EventBus(job_id="err-test", redactor=Redactor(RedactionPolicy()))

        with pytest.raises(SandboxLifecycleError):
            await lifecycle.run_job(
                "err-test",
                bus,
                git_url="https://github.com/bad/repo",
                pat="ghp_test",
            )
        assert len(backend.destroy_calls) >= 1
