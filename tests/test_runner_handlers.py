"""Tests for runner tool handler functions and registration."""

from pathlib import Path
from unittest.mock import patch

from e2e_agent.enums import ToolGroup
from e2e_agent.runner.handlers import (
    register_runner_tools,
    runner_parse_result,
    runner_run,
    runner_update_snapshots,
)
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry


def _make_ctx(tmp_path: Path) -> ToolContext:
    from e2e_agent.events import EventBus
    from e2e_agent.policies import NetworkPolicy, PathPolicy

    return ToolContext(
        project_root=tmp_path,
        path_policy=PathPolicy(
            project_root=tmp_path,
            test_dirs=[tmp_path / "tests"],
            patchable_paths=[],
            readable_paths=[tmp_path],
        ),
        network_policy=NetworkPolicy(
            base_url="http://localhost:3000",
            allow_domains=[],
            deny_domains=[],
        ),
        bus=EventBus(job_id="test-job"),
    )


@patch("e2e_agent.runner.handlers.run_spec")
@patch("e2e_agent.runner.handlers.parse_json_report")
async def test_runner_run_passed(mock_parse, mock_run, tmp_path):
    from e2e_agent.runner.types import PlaywrightOutput, TestSuite

    mock_run.return_value = PlaywrightOutput(
        exit_code=0, stdout='{"suites": []}', stderr="", duration_ms=1000
    )
    mock_parse.return_value = TestSuite(file="test.spec.ts", results=[], total=0, passed=0)

    ctx = _make_ctx(tmp_path)
    result = await runner_run(ctx, spec_path="tests/login.spec.ts")
    assert result.ok is True
    assert result.value is not None
    assert result.value.status == "passed"


@patch("e2e_agent.runner.handlers.run_spec")
@patch("e2e_agent.runner.handlers.parse_json_report")
async def test_runner_run_failed(mock_parse, mock_run, tmp_path):
    from e2e_agent.runner.types import PlaywrightOutput

    mock_run.return_value = PlaywrightOutput(
        exit_code=1, stdout="{}", stderr="1 failed", duration_ms=2000
    )
    mock_parse.return_value = None

    ctx = _make_ctx(tmp_path)
    result = await runner_run(ctx, spec_path="tests/login.spec.ts")
    assert result.ok is True
    assert result.value is not None
    assert result.value.status == "failed"


@patch("e2e_agent.runner.handlers.run_spec")
async def test_runner_run_timeout(mock_run, tmp_path):
    from e2e_agent.runner.types import PlaywrightOutput

    mock_run.return_value = PlaywrightOutput(
        exit_code=124, stdout="", stderr="timed out", duration_ms=30000, timed_out=True
    )

    ctx = _make_ctx(tmp_path)
    result = await runner_run(ctx, spec_path="test.spec.ts")
    assert result.ok is True
    assert result.value.status == "error"


async def test_runner_parse_result(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await runner_parse_result(
        ctx,
        stdout='{"config":{},"suites":[{"title":"t.spec.ts","file":"t.spec.ts",'
        '"specs":[{"title":"test a","ok":true,"line":1,"tests":[{"projectName":"c",'
        '"results":[{"status":"passed","duration":100,"errors":[],"attachments":[]}]}]}],'
        '"suites":[]}]}',
        stderr="",
        exit_code=0,
    )
    assert result.ok is True
    assert result.value is not None
    assert result.value.total == 1
    assert result.value.passed == 1


async def test_runner_parse_result_invalid_json(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await runner_parse_result(ctx, stdout="not json", stderr="", exit_code=1)
    assert result.ok is False


async def test_runner_update_snapshots_p1(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await runner_update_snapshots(ctx)
    assert result.ok is False
    assert "not available" in (result.error or "").lower()


def test_register_runner_tools():
    registry = ToolRegistry()
    register_runner_tools(registry)

    tools = registry.list_group(ToolGroup.PLAYWRIGHT_RUNNER)
    names = sorted(t.name for t in tools)
    assert names == ["parse_result", "run", "update_snapshots"]


def test_runner_run_timeout_config():
    from e2e_agent.runner.handlers import runner_run

    td = runner_run._tool_def
    assert td.timeout_s == 60.0
    assert td.group == ToolGroup.PLAYWRIGHT_RUNNER


def test_runner_parse_result_read_only():
    from e2e_agent.runner.handlers import runner_parse_result

    td = runner_parse_result._tool_def
    assert td.read_only is True
