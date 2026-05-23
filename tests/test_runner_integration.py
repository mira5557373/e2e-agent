"""Integration tests for the runner pipeline: parse -> convert -> tool registration."""

import json
from unittest.mock import patch

from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import ToolGroup
from e2e_agent.events import EventBus
from e2e_agent.policies import NetworkPolicy, PathPolicy
from e2e_agent.runner import (
    PlaywrightOutput,
    output_to_run_result,
    parse_json_report,
    register_runner_tools,
)
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry, call_tool
from e2e_agent.tools.stubs import register_p1_tools


def test_parse_and_convert_pipeline():
    """Full pipeline: JSON string -> TestSuite -> RunResult."""
    report_json = json.dumps(
        {
            "config": {},
            "suites": [
                {
                    "title": "flow.spec.ts",
                    "file": "tests/flow.spec.ts",
                    "specs": [
                        {
                            "title": "complete flow",
                            "ok": True,
                            "line": 3,
                            "tests": [
                                {
                                    "projectName": "chromium",
                                    "results": [
                                        {
                                            "status": "passed",
                                            "duration": 2500,
                                            "errors": [],
                                            "attachments": [],
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                    "suites": [],
                }
            ],
        }
    )

    suite = parse_json_report(report_json)
    assert suite is not None
    assert suite.passed == 1

    output = PlaywrightOutput(exit_code=0, stdout=report_json, stderr="", duration_ms=3000)
    run_result = output_to_run_result(output, suite)
    assert isinstance(run_result, RunResult)
    assert run_result.status == "passed"
    assert run_result.duration_ms == 3000


def test_failed_pipeline_with_artifacts():
    """Failed test with screenshot attachment flows through to RunResult."""
    report_json = json.dumps(
        {
            "config": {},
            "suites": [
                {
                    "title": "broken.spec.ts",
                    "file": "tests/broken.spec.ts",
                    "specs": [
                        {
                            "title": "broken test",
                            "ok": False,
                            "line": 3,
                            "tests": [
                                {
                                    "projectName": "chromium",
                                    "results": [
                                        {
                                            "status": "failed",
                                            "duration": 5000,
                                            "errors": [
                                                {
                                                    "message": "Locator not found",
                                                    "stack": "at line 5",
                                                }
                                            ],
                                            "attachments": [
                                                {
                                                    "name": "screenshot",
                                                    "contentType": "image/png",
                                                    "path": "results/fail.png",
                                                },
                                                {
                                                    "name": "trace",
                                                    "contentType": "application/zip",
                                                    "path": "results/trace.zip",
                                                },
                                            ],
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                    "suites": [],
                }
            ],
        }
    )

    suite = parse_json_report(report_json)
    assert suite is not None
    assert suite.failed == 1
    assert suite.results[0].error_message == "Locator not found"

    output = PlaywrightOutput(exit_code=1, stdout=report_json, stderr="", duration_ms=6000)
    run_result = output_to_run_result(output, suite)
    assert run_result.status == "failed"
    assert run_result.screenshot_paths == ["results/fail.png"]
    assert run_result.trace_path == "results/trace.zip"


def test_registry_with_real_runner_tools():
    """Real runner tools + stubs for other groups coexist without conflicts."""
    registry = ToolRegistry()
    register_runner_tools(registry)
    register_p1_tools(registry, skip_groups={ToolGroup.PLAYWRIGHT_RUNNER})

    runner_tools = registry.list_group(ToolGroup.PLAYWRIGHT_RUNNER)
    assert len(runner_tools) == 3
    names = sorted(t.name for t in runner_tools)
    assert names == ["parse_result", "run", "update_snapshots"]

    browser_tools = registry.list_group(ToolGroup.BROWSER)
    assert len(browser_tools) > 0


@patch("e2e_agent.runner.handlers.run_spec")
@patch("e2e_agent.runner.handlers.parse_json_report")
async def test_call_tool_runner_run(mock_parse, mock_run, tmp_path):
    """call_tool with a real runner_run ToolDef works end-to-end."""
    from e2e_agent.runner.handlers import runner_run
    from e2e_agent.runner.types import TestSuite

    mock_run.return_value = PlaywrightOutput(
        exit_code=0, stdout='{"suites": []}', stderr="", duration_ms=1000
    )
    mock_parse.return_value = TestSuite(file="t.spec.ts", results=[], total=0, passed=0)

    ctx = ToolContext(
        project_root=tmp_path,
        path_policy=PathPolicy(
            project_root=tmp_path, test_dirs=[], patchable_paths=[], readable_paths=[]
        ),
        network_policy=NetworkPolicy(
            base_url="http://localhost:3000", allow_domains=[], deny_domains=[]
        ),
        bus=EventBus(job_id="test"),
    )

    result = await call_tool(runner_run._tool_def, ctx, spec_path="test.spec.ts")
    assert result.ok is True
    assert result.value.status == "passed"
    assert result.value.duration_ms == 1000
    assert result.tool_version == 1
