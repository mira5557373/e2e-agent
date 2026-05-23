"""Tests for sandbox run_fn wiring and integration (spec §9.4)."""

import pytest

from e2e_agent.events import EventBus
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend
from e2e_agent.service.orchestrator.types import ExecResult, SandboxConfig
from e2e_agent.service.orchestrator.wiring import (
    build_sandbox_run_fn,
    sandbox_config_from_service,
)


class TestSandboxConfigFromService:
    def test_extracts_config(self):
        svc = ServiceConfig(
            database_url="postgresql+asyncpg://x",
            secret_key="a" * 32,
            sandbox_cpus=4,
            sandbox_memory_mb=8192,
            sandbox_image="custom:v1",
            sandbox_runtime="runc",
            sandbox_pid_limit=2048,
            sandbox_disk_mb=16384,
            sandbox_install_timeout_s=600,
            sandbox_exec_timeout_s=7200,
        )
        cfg = sandbox_config_from_service(svc)
        assert isinstance(cfg, SandboxConfig)
        assert cfg.cpus == 4
        assert cfg.memory_mb == 8192
        assert cfg.image == "custom:v1"
        assert cfg.runtime == "runc"
        assert cfg.pid_limit == 2048
        assert cfg.disk_mb == 16384
        assert cfg.install_timeout_s == 600
        assert cfg.exec_timeout_s == 7200

    def test_defaults(self):
        svc = ServiceConfig(database_url="postgresql+asyncpg://x", secret_key="a" * 32)
        cfg = sandbox_config_from_service(svc)
        assert cfg.cpus == 2
        assert cfg.memory_mb == 4096


class TestBuildSandboxRunFn:
    async def test_returns_callable(self):
        backend = StubSandboxBackend()
        config = SandboxConfig()
        run_fn = build_sandbox_run_fn(
            backend,
            config,
            job_id="job-1",
            git_url="https://github.com/o/r.git",
        )
        assert callable(run_fn)

    async def test_run_fn_executes_lifecycle(self):
        backend = StubSandboxBackend()
        config = SandboxConfig()
        run_fn = build_sandbox_run_fn(
            backend,
            config,
            job_id="job-1",
            git_url="https://github.com/o/r.git",
        )
        bus = EventBus(job_id="job-1")
        collected = []
        bus.subscribe(collected.append)
        await run_fn(bus)
        types = [type(e).__name__ for e in collected]
        assert "SandboxAllocated" in types
        assert "SandboxReleased" in types
        assert backend.create_calls
        assert backend.destroy_calls

    async def test_run_fn_passes_options(self):
        backend = StubSandboxBackend()
        config = SandboxConfig()
        run_fn = build_sandbox_run_fn(
            backend,
            config,
            job_id="job-1",
            git_url="https://github.com/o/r.git",
            mode="repair",
            prompt="fix login",
            scope=["auth/**"],
            base_branch="develop",
            env_vars={"KEY": "val"},
        )
        bus = EventBus(job_id="job-1")
        await run_fn(bus)
        agent_calls = [c for c in backend.exec_calls if c[1] and c[1][0] == "e2e-agent"]
        assert len(agent_calls) == 1
        cmd = agent_calls[0][1]
        assert "repair" in cmd
        assert "fix login" in cmd

    async def test_run_fn_propagates_lifecycle_error(self):
        backend = StubSandboxBackend()
        backend.set_exec_result(
            "git clone",
            ExecResult(exit_code=128, stdout="", stderr="denied", duration_ms=50),
        )
        config = SandboxConfig()
        run_fn = build_sandbox_run_fn(
            backend,
            config,
            job_id="job-1",
            git_url="https://github.com/o/r.git",
        )
        bus = EventBus(job_id="job-1")
        from e2e_agent.exceptions import SandboxLifecycleError

        with pytest.raises(SandboxLifecycleError):
            await run_fn(bus)
        assert backend.destroy_calls, "must teardown on error"


class TestEndToEndSmoke:
    async def test_full_pipeline_events(self):
        backend = StubSandboxBackend()
        config = SandboxConfig()
        run_fn = build_sandbox_run_fn(
            backend,
            config,
            job_id="smoke-1",
            git_url="https://github.com/o/r.git",
            env_vars={"BASE_URL": "http://app:3000"},
        )
        bus = EventBus(job_id="smoke-1")
        all_events = []
        bus.subscribe(all_events.append)
        await run_fn(bus)

        event_types = [type(e).__name__ for e in all_events]
        assert event_types[0] == "SandboxAllocated"
        assert event_types[-1] == "SandboxReleased"
        assert len(all_events) == 2

        alloc = all_events[0]
        assert alloc.sandbox_id == "sb-smoke-1"
        assert alloc.seq == 1
        released = all_events[1]
        assert released.sandbox_id == "sb-smoke-1"
        assert released.seq == 2
