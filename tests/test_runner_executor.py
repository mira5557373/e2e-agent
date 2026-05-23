"""Tests for Playwright subprocess executor (mocked subprocess)."""

from unittest.mock import AsyncMock, MagicMock, patch

from e2e_agent.runner.executor import run_spec
from e2e_agent.runner.types import PlaywrightOutput


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_passed(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b'{"suites": []}', b"")
    mock_proc.returncode = 0
    mock_exec.return_value = mock_proc

    result = await run_spec("test.spec.ts", project_root="/tmp/project")
    assert isinstance(result, PlaywrightOutput)
    assert result.exit_code == 0
    assert result.timed_out is False
    assert result.stdout == '{"suites": []}'
    assert result.stderr == ""
    assert result.duration_ms >= 0


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_failed(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b'{"suites": []}', b"1 test failed")
    mock_proc.returncode = 1
    mock_exec.return_value = mock_proc

    result = await run_spec("test.spec.ts", project_root="/tmp/project")
    assert result.exit_code == 1
    assert result.timed_out is False
    assert result.stderr == "1 test failed"


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_timeout(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.side_effect = TimeoutError()
    mock_proc.kill = MagicMock()
    mock_proc.wait = AsyncMock()
    mock_exec.return_value = mock_proc

    result = await run_spec("test.spec.ts", project_root="/tmp/project", timeout_s=1)
    assert result.timed_out is True
    assert result.exit_code == 124
    mock_proc.kill.assert_called_once()


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_command_construction(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b"{}", b"")
    mock_proc.returncode = 0
    mock_exec.return_value = mock_proc

    await run_spec(
        "tests/login.spec.ts",
        project_root="/app",
        headed=True,
        workers=2,
    )

    call_args = mock_exec.call_args
    cmd = call_args[0]
    assert "npx" in cmd[0]
    assert "playwright" in cmd
    assert "test" in cmd
    assert "tests/login.spec.ts" in cmd
    assert "--reporter=json" in cmd
    assert "--workers=2" in cmd
    assert "--headed" in cmd


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_default_workers(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b"{}", b"")
    mock_proc.returncode = 0
    mock_exec.return_value = mock_proc

    await run_spec("test.spec.ts", project_root="/app")

    call_args = mock_exec.call_args
    cmd = call_args[0]
    assert "--workers=1" in cmd
    assert "--headed" not in cmd


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_cwd(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b"{}", b"")
    mock_proc.returncode = 0
    mock_exec.return_value = mock_proc

    await run_spec("test.spec.ts", project_root="/my/project")

    call_kwargs = mock_exec.call_args[1]
    assert call_kwargs["cwd"] == "/my/project"


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_captures_stderr(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b"", b"Error: Cannot find module")
    mock_proc.returncode = 1
    mock_exec.return_value = mock_proc

    result = await run_spec("test.spec.ts", project_root="/tmp")
    assert "Cannot find module" in result.stderr
