"""Tests for SandboxLifecycle (spec §9.4)."""

import pytest

from e2e_agent.events import EventBus, SandboxAllocated, SandboxReleased
from e2e_agent.service.orchestrator.lifecycle import SandboxLifecycle
from e2e_agent.service.orchestrator.types import ExecResult, SandboxState


@pytest.fixture
def lifecycle(stub_backend, sandbox_config):
    return SandboxLifecycle(backend=stub_backend, config=sandbox_config)


@pytest.fixture
def bus():
    return EventBus(job_id="test-job-1")


class TestAllocate:
    async def test_creates_sandbox(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        assert info.sandbox_id == "sb-job-1"
        assert info.state == SandboxState.RUNNING
        assert info.job_id == "job-1"
        assert info.allocated_at is not None
        assert "sb-job-1" in stub_backend.create_calls

    async def test_emits_sandbox_allocated(self, lifecycle, bus):
        collected = []
        bus.subscribe(collected.append)
        await lifecycle.allocate("job-1", bus)
        alloc_events = [e for e in collected if isinstance(e, SandboxAllocated)]
        assert len(alloc_events) == 1
        assert alloc_events[0].sandbox_id == "sb-job-1"
        assert alloc_events[0].region == "local"


class TestTeardown:
    async def test_destroys_sandbox(self, lifecycle, bus, stub_backend, sandbox_config):
        await stub_backend.create("sb-job-1", sandbox_config)
        await lifecycle.teardown("sb-job-1", bus)
        assert "sb-job-1" in stub_backend.destroy_calls
        assert await stub_backend.get_info("sb-job-1") is None

    async def test_emits_sandbox_released(self, lifecycle, bus, stub_backend, sandbox_config):
        await stub_backend.create("sb-job-1", sandbox_config)
        collected = []
        bus.subscribe(collected.append)
        await lifecycle.teardown("sb-job-1", bus)
        released = [e for e in collected if isinstance(e, SandboxReleased)]
        assert len(released) == 1
        assert released[0].sandbox_id == "sb-job-1"


class TestCloneRepo:
    async def test_basic_clone(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        result = await lifecycle.clone_repo(info.sandbox_id, "https://github.com/o/r.git")
        assert result.exit_code == 0
        calls = [c for c in stub_backend.exec_calls if c[1][0] == "git"]
        assert len(calls) == 1
        cmd = calls[0][1]
        assert "clone" in cmd
        assert "--depth=1" in cmd
        assert "https://github.com/o/r.git" in cmd
        assert "/workspace" in cmd

    async def test_clone_with_branch(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        await lifecycle.clone_repo(
            info.sandbox_id,
            "https://github.com/o/r.git",
            base_branch="develop",
        )
        cmd = stub_backend.exec_calls[-1][1]
        assert "--branch" in cmd
        assert "develop" in cmd

    async def test_clone_with_pat(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        await lifecycle.clone_repo(
            info.sandbox_id,
            "https://github.com/o/r.git",
            pat="ghp_secret123",
        )
        cmd = stub_backend.exec_calls[-1][1]
        clone_url = [a for a in cmd if "github.com" in a][0]
        assert clone_url == "https://ghp_secret123@github.com/o/r.git"

    async def test_clone_failure(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        stub_backend.set_exec_result(
            "git clone",
            ExecResult(exit_code=128, stdout="", stderr="auth failed", duration_ms=50),
        )
        result = await lifecycle.clone_repo(info.sandbox_id, "https://github.com/o/r.git")
        assert result.exit_code == 128


class TestInstallDeps:
    async def test_detects_pnpm(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        stub_backend.set_exec_result(
            "test -f /workspace/pnpm-lock.yaml",
            ExecResult(exit_code=0, stdout="", stderr="", duration_ms=10),
        )
        await lifecycle.install_deps(info.sandbox_id)
        install_calls = [c for c in stub_backend.exec_calls if c[1] and c[1][0] in ("pnpm", "npm")]
        assert len(install_calls) == 1
        assert install_calls[0][1][0] == "pnpm"
        assert "--ignore-scripts" in install_calls[0][1]

    async def test_falls_back_to_npm(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        stub_backend.set_exec_result(
            "test -f /workspace/pnpm-lock.yaml",
            ExecResult(exit_code=1, stdout="", stderr="", duration_ms=10),
        )
        await lifecycle.install_deps(info.sandbox_id)
        install_calls = [c for c in stub_backend.exec_calls if c[1] and c[1][0] in ("pnpm", "npm")]
        assert len(install_calls) == 1
        assert install_calls[0][1][0] == "npm"
        assert "ci" in install_calls[0][1]
        assert "--ignore-scripts" in install_calls[0][1]
