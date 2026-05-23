"""Tool handlers for the playwright_runner.* tool group (spec section 6.3)."""

from __future__ import annotations

from typing import Any

from e2e_agent.enums import ErrorKind, ToolGroup
from e2e_agent.runner.executor import run_spec
from e2e_agent.runner.parser import output_to_run_result, parse_json_report
from e2e_agent.tools.registry import ToolRegistry, tool_def
from e2e_agent.types import ToolResult


@tool_def(
    "run",
    ToolGroup.PLAYWRIGHT_RUNNER,
    timeout_s=60.0,
    description="Run a Playwright test spec and return RunResult",
)
async def runner_run(ctx: Any, *, spec_path: str) -> ToolResult:
    """Execute a Playwright spec via subprocess and return the RunResult."""
    project_root = str(ctx.project_root)
    timeout_s = 300
    headed = False
    workers = 1

    config = ctx.config
    if config is not None:
        if hasattr(config, "budgets"):
            timeout_s = getattr(config.budgets, "per_spec_exec_timeout_s", 300)
        if hasattr(config, "runner"):
            headed = getattr(config.runner, "headed", False)
            workers = getattr(config.runner, "workers", 1)

    output = await run_spec(
        spec_path,
        project_root=project_root,
        timeout_s=timeout_s,
        headed=headed,
        workers=workers,
    )

    suite = parse_json_report(output.stdout)
    run_result = output_to_run_result(output, suite)
    return ToolResult(ok=True, value=run_result)


@tool_def(
    "parse_result",
    ToolGroup.PLAYWRIGHT_RUNNER,
    timeout_s=5.0,
    description="Parse Playwright JSON reporter output into a TestSuite",
    read_only=True,
)
async def runner_parse_result(
    ctx: Any, *, stdout: str, stderr: str = "", exit_code: int = 1
) -> ToolResult:
    """Parse raw Playwright output into structured TestSuite."""
    suite = parse_json_report(stdout)
    if suite is None:
        return ToolResult(
            ok=False,
            error="Could not parse Playwright JSON output",
            error_kind=ErrorKind.INVALID,
        )
    return ToolResult(ok=True, value=suite)


@tool_def(
    "update_snapshots",
    ToolGroup.PLAYWRIGHT_RUNNER,
    timeout_s=60.0,
    description="Update visual snapshots (not available in P1)",
)
async def runner_update_snapshots(ctx: Any) -> ToolResult:
    """Visual snapshot updates are not available in Phase 1."""
    return ToolResult(
        ok=False,
        error="Visual snapshot updates not available in P1",
        error_kind=ErrorKind.FORBIDDEN,
    )


def register_runner_tools(registry: ToolRegistry) -> None:
    """Register real playwright_runner.* tool implementations."""
    for fn in [runner_run, runner_parse_result, runner_update_snapshots]:
        registry.register(fn._tool_def)
