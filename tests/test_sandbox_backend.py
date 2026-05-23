"""Tests for SandboxBackend protocol and StubSandboxBackend (spec §9.4)."""

from e2e_agent.service.orchestrator.backend import SandboxBackend
from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend
from e2e_agent.service.orchestrator.types import (
    ExecResult,
    SandboxState,
)


class TestProtocolConformance:
    def test_stub_satisfies_protocol(self):
        backend = StubSandboxBackend()
        assert isinstance(backend, SandboxBackend)


class TestStubCreate:
    async def test_create_returns_info(self, stub_backend, sandbox_config):
        info = await stub_backend.create("sb-1", sandbox_config)
        assert info.sandbox_id == "sb-1"
        assert info.state == SandboxState.WARM
        assert info.created_at > 0

    async def test_create_tracks_call(self, stub_backend, sandbox_config):
        await stub_backend.create("sb-1", sandbox_config)
        assert "sb-1" in stub_backend.create_calls


class TestStubDestroy:
    async def test_destroy_removes_sandbox(self, stub_backend, sandbox_config):
        await stub_backend.create("sb-1", sandbox_config)
        await stub_backend.destroy("sb-1")
        assert await stub_backend.get_info("sb-1") is None

    async def test_destroy_tracks_call(self, stub_backend, sandbox_config):
        await stub_backend.create("sb-1", sandbox_config)
        await stub_backend.destroy("sb-1")
        assert "sb-1" in stub_backend.destroy_calls

    async def test_destroy_nonexistent_is_safe(self, stub_backend):
        await stub_backend.destroy("nonexistent")
        assert "nonexistent" in stub_backend.destroy_calls


class TestStubExecCommand:
    async def test_default_success(self, stub_backend, sandbox_config):
        await stub_backend.create("sb-1", sandbox_config)
        result = await stub_backend.exec_command("sb-1", ["echo", "hello"])
        assert result.exit_code == 0
        assert result.duration_ms == 100

    async def test_override_by_prefix(self, stub_backend, sandbox_config):
        await stub_backend.create("sb-1", sandbox_config)
        stub_backend.set_exec_result(
            "git clone",
            ExecResult(exit_code=128, stdout="", stderr="auth failed", duration_ms=50),
        )
        result = await stub_backend.exec_command("sb-1", ["git", "clone", "https://example.com"])
        assert result.exit_code == 128
        assert result.stderr == "auth failed"

    async def test_nonexistent_sandbox(self, stub_backend):
        result = await stub_backend.exec_command("missing", ["ls"])
        assert result.exit_code == 1
        assert "not found" in result.stderr

    async def test_tracks_calls(self, stub_backend, sandbox_config):
        await stub_backend.create("sb-1", sandbox_config)
        await stub_backend.exec_command("sb-1", ["npm", "ci"], cwd="/workspace")
        assert ("sb-1", ["npm", "ci"]) in stub_backend.exec_calls


class TestStubFileOps:
    async def test_write_then_read(self, stub_backend, sandbox_config):
        await stub_backend.create("sb-1", sandbox_config)
        await stub_backend.write_file("sb-1", "/app/.env", b"KEY=val")
        content = await stub_backend.read_file("sb-1", "/app/.env")
        assert content == b"KEY=val"

    async def test_read_missing_file(self, stub_backend, sandbox_config):
        await stub_backend.create("sb-1", sandbox_config)
        content = await stub_backend.read_file("sb-1", "/no/such/file")
        assert content == b""


class TestStubHealthCheck:
    async def test_healthy_sandbox(self, stub_backend, sandbox_config):
        await stub_backend.create("sb-1", sandbox_config)
        assert await stub_backend.health_check("sb-1") is True

    async def test_destroyed_sandbox(self, stub_backend, sandbox_config):
        await stub_backend.create("sb-1", sandbox_config)
        await stub_backend.destroy("sb-1")
        assert await stub_backend.health_check("sb-1") is False


class TestStubGetInfo:
    async def test_existing(self, stub_backend, sandbox_config):
        await stub_backend.create("sb-1", sandbox_config)
        info = await stub_backend.get_info("sb-1")
        assert info is not None
        assert info.sandbox_id == "sb-1"

    async def test_nonexistent(self, stub_backend):
        info = await stub_backend.get_info("missing")
        assert info is None
