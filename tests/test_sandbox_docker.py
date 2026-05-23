"""Tests for DockerSandboxBackend (spec §9.4, §11)."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from e2e_agent.service.orchestrator.backend import SandboxBackend
from e2e_agent.service.orchestrator.docker_backend import DockerSandboxBackend
from e2e_agent.service.orchestrator.types import SandboxConfig, SandboxState


@pytest.fixture
def docker_config():
    return SandboxConfig(runtime="runsc", cpus=2, memory_mb=4096, pid_limit=1024)


@pytest.fixture
def mock_process():
    proc = AsyncMock()
    proc.communicate = AsyncMock(return_value=(b"abc123\n", b""))
    proc.returncode = 0
    proc.kill = MagicMock()  # Process.kill() is synchronous
    proc.wait = AsyncMock()
    return proc


class TestProtocol:
    def test_satisfies_backend(self):
        backend = DockerSandboxBackend()
        assert isinstance(backend, SandboxBackend)


class TestCreate:
    async def test_builds_correct_docker_command(self, docker_config, mock_process):
        with patch("asyncio.create_subprocess_exec", return_value=mock_process) as mock_exec:
            backend = DockerSandboxBackend()
            await backend.create("sb-1", docker_config)
            args = mock_exec.call_args_list[0][0]
            assert args[0] == "docker"
            assert "create" in args
            assert "--name" in args
            assert "sb-1" in args
            assert "--cpus" in args
            assert "2" in args
            assert "--memory" in args
            assert "4096m" in args
            assert "--pids-limit" in args
            assert "1024" in args
            assert "--runtime" in args
            assert "runsc" in args

    async def test_starts_container(self, docker_config, mock_process):
        with patch("asyncio.create_subprocess_exec", return_value=mock_process):
            backend = DockerSandboxBackend()
            info = await backend.create("sb-1", docker_config)
            assert info.sandbox_id == "sb-1"
            assert info.state == SandboxState.WARM

    async def test_no_swap_flag(self, docker_config, mock_process):
        docker_config.no_swap = True
        with patch("asyncio.create_subprocess_exec", return_value=mock_process) as mock_exec:
            backend = DockerSandboxBackend()
            await backend.create("sb-1", docker_config)
            args = mock_exec.call_args_list[0][0]
            assert "--memory-swap" in args
            assert "4096m" in args

    async def test_tmpfs_mount(self, docker_config, mock_process):
        with patch("asyncio.create_subprocess_exec", return_value=mock_process) as mock_exec:
            backend = DockerSandboxBackend()
            await backend.create("sb-1", docker_config)
            args = mock_exec.call_args_list[0][0]
            assert "--tmpfs" in args
            tmpfs_idx = list(args).index("--tmpfs")
            assert f"/workspace:size={docker_config.disk_mb}m" in args[tmpfs_idx + 1]


class TestDestroy:
    async def test_removes_container(self, docker_config, mock_process):
        with patch("asyncio.create_subprocess_exec", return_value=mock_process):
            backend = DockerSandboxBackend()
            await backend.create("sb-1", docker_config)
            await backend.destroy("sb-1")
            # Verify docker rm -f was called
            calls = [c[0] for c in asyncio.create_subprocess_exec.call_args_list]
            rm_calls = [c for c in calls if "rm" in c]
            assert len(rm_calls) >= 1


class TestExecCommand:
    async def test_basic_exec(self, docker_config, mock_process):
        mock_process.communicate = AsyncMock(return_value=(b"hello\n", b""))
        with patch("asyncio.create_subprocess_exec", return_value=mock_process):
            backend = DockerSandboxBackend()
            await backend.create("sb-1", docker_config)
            result = await backend.exec_command("sb-1", ["echo", "hello"])
            assert result.exit_code == 0
            assert result.stdout == "hello\n"

    async def test_exec_with_cwd_and_env(self, docker_config, mock_process):
        with patch("asyncio.create_subprocess_exec", return_value=mock_process) as mock_exec:
            backend = DockerSandboxBackend()
            await backend.create("sb-1", docker_config)
            await backend.exec_command(
                "sb-1",
                ["ls"],
                cwd="/workspace",
                env={"FOO": "bar"},
            )
            args = mock_exec.call_args[0]
            assert "-w" in args
            assert "/workspace" in args
            assert "-e" in args
            assert "FOO=bar" in args

    async def test_exec_nonexistent_sandbox(self, docker_config):
        backend = DockerSandboxBackend()
        result = await backend.exec_command("missing", ["ls"])
        assert result.exit_code == 1
        assert "not found" in result.stderr

    async def test_exec_timeout(self, docker_config, mock_process):
        with patch("asyncio.create_subprocess_exec", return_value=mock_process):
            backend = DockerSandboxBackend()
            await backend.create("sb-1", docker_config)
            # Now set the side_effect after create so only exec_command hits it
            mock_process.communicate = AsyncMock(side_effect=TimeoutError)
            result = await backend.exec_command("sb-1", ["sleep", "999"], timeout_s=1)
            assert result.exit_code == 124
            assert result.timed_out is True
