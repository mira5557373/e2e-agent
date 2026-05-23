"""Tests for sandbox orchestrator types and exception (spec §9.4)."""

from e2e_agent.exceptions import E2eAgentError, SandboxLifecycleError
from e2e_agent.service.orchestrator.types import (
    ExecResult,
    PoolConfig,
    SandboxConfig,
    SandboxInfo,
    SandboxState,
)


class TestSandboxLifecycleError:
    def test_inherits_base(self):
        err = SandboxLifecycleError("clone failed", step="clone", sandbox_id="sb-1")
        assert isinstance(err, E2eAgentError)

    def test_fields(self):
        err = SandboxLifecycleError("install timed out", step="install", sandbox_id="sb-2")
        assert str(err) == "install timed out"
        assert err.step == "install"
        assert err.sandbox_id == "sb-2"


class TestSandboxState:
    def test_values(self):
        assert SandboxState.WARM == "warm"
        assert SandboxState.ALLOCATING == "allocating"
        assert SandboxState.RUNNING == "running"
        assert SandboxState.COMPLETING == "completing"
        assert SandboxState.RELEASED == "released"
        assert SandboxState.CRASHED == "crashed"

    def test_is_str(self):
        assert isinstance(SandboxState.WARM, str)


class TestSandboxConfig:
    def test_defaults(self):
        cfg = SandboxConfig()
        assert cfg.image == "e2e-agent-sandbox:latest"
        assert cfg.cpus == 2
        assert cfg.memory_mb == 4096
        assert cfg.disk_mb == 8192
        assert cfg.pid_limit == 1024
        assert cfg.no_swap is True
        assert cfg.install_timeout_s == 300
        assert cfg.exec_timeout_s == 14400
        assert cfg.runtime == "runsc"

    def test_custom_values(self):
        cfg = SandboxConfig(cpus=4, memory_mb=8192, runtime="runc")
        assert cfg.cpus == 4
        assert cfg.memory_mb == 8192
        assert cfg.runtime == "runc"


class TestPoolConfig:
    def test_defaults(self):
        cfg = PoolConfig()
        assert cfg.min_size == 2
        assert cfg.max_size == 32
        assert cfg.scale_factor == 2


class TestSandboxInfo:
    def test_fields(self):
        info = SandboxInfo(sandbox_id="sb-1", state=SandboxState.WARM)
        assert info.sandbox_id == "sb-1"
        assert info.state == SandboxState.WARM
        assert info.job_id is None
        assert info.region == "local"
        assert info.created_at == 0.0
        assert info.allocated_at is None

    def test_with_job(self):
        info = SandboxInfo(
            sandbox_id="sb-2",
            state=SandboxState.RUNNING,
            job_id="j1",
            region="us-east-1",
            created_at=1000.0,
            allocated_at=1001.0,
        )
        assert info.job_id == "j1"
        assert info.allocated_at == 1001.0


class TestExecResult:
    def test_success(self):
        r = ExecResult(exit_code=0, stdout="ok", stderr="", duration_ms=150)
        assert r.exit_code == 0
        assert r.timed_out is False

    def test_timeout(self):
        r = ExecResult(
            exit_code=124, stdout="", stderr="timed out", duration_ms=30000, timed_out=True
        )
        assert r.timed_out is True
        assert r.exit_code == 124
