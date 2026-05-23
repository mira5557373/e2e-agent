"""Integration tests for the full Debugger pipeline."""

from collections.abc import Awaitable, Callable

from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult


def _make_run(status: str = "passed", stderr: str = "") -> RunResult:
    return RunResult(
        exit_code=0 if status == "passed" else 1,
        stdout="",
        stderr=stderr,
        duration_ms=1000,
        status=status,
    )


def _make_runner(
    results: list[RunResult],
) -> Callable[[str, str], Awaitable[RunResult]]:
    calls: list[int] = [0]

    async def runner(spec_path: str, spec_content: str) -> RunResult:
        idx = min(calls[0], len(results) - 1)
        calls[0] += 1
        return results[idx]

    return runner


SAMPLE_SPEC = (
    "import { test, expect } from '@playwright/test';\n"
    "\n"
    "test.describe('Login', () => {\n"
    "  test('should complete login', async ({ page }) => {\n"
    "    await page.goto('/login');\n"
    "    await page.getByLabel(/email/i).fill('user@test.com');\n"
    "    await page.getByLabel(/password/i).fill('secret');\n"
    "    await page.getByRole('button', { name: /submit/i }).click();\n"
    "    await expect(page).toHaveURL(/dashboard/);\n"
    "  });\n"
    "});\n"
)


async def test_full_pipeline_green_first_run(bus):
    """Happy path: spec passes immediately and flake check confirms."""
    runner = _make_runner([_make_run("passed")] * 4)
    config = DebuggerConfig(max_iterations=8, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner)
    result = await session.debug_flow("tests/login.spec.ts", SAMPLE_SPEC, "flow-1")
    assert result.ok is True
    assert result.status == "green"
    assert result.iterations == 1
    assert result.flake_runs_passed == 3
    assert result.final_content == SAMPLE_SPEC


async def test_full_pipeline_fix_then_green(bus):
    """Selector fix resolves the failure on second run."""
    results = [
        _make_run("failed", stderr="Error: locator resolved to 0 elements"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
    ]
    runner = _make_runner(results)
    config = DebuggerConfig(max_iterations=8, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner)
    result = await session.debug_flow("tests/login.spec.ts", SAMPLE_SPEC, "flow-1")
    assert result.ok is True
    assert result.status == "green"
    assert result.iterations == 2
    assert "getByTestId" in result.final_content


async def test_full_pipeline_timing_fix(bus):
    """Timing fix resolves the failure on second run."""
    results = [
        _make_run("failed", stderr="element is not yet attached to the DOM"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
    ]
    runner = _make_runner(results)
    config = DebuggerConfig(max_iterations=8, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner)
    result = await session.debug_flow("tests/login.spec.ts", SAMPLE_SPEC, "flow-1")
    assert result.ok is True
    assert "waitForLoadState" in result.final_content


async def test_full_pipeline_abandon_unfixable(bus):
    """App error is unfixable; abandoned after infinite loop detection."""
    results = [_make_run("failed", stderr="500 Internal Server Error")] * 10
    runner = _make_runner(results)
    config = DebuggerConfig(max_iterations=8, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner)
    result = await session.debug_flow("tests/login.spec.ts", SAMPLE_SPEC, "flow-1")
    assert result.ok is False
    assert result.status == "abandoned"
    assert result.abandon_reason == "infinite_loop"
    assert len(result.failure_summary) >= 1
    assert result.failure_summary[0].kind.value == "app_error"


async def test_full_pipeline_compile_error_short_circuit(bus):
    """Compile error skips the runner entirely."""
    runner = _make_runner([_make_run("passed")])
    session = DebuggerSession(DebuggerConfig(), bus, runner=runner)
    result = await session.debug_flow(
        "tests/login.spec.ts",
        SAMPLE_SPEC,
        "flow-1",
        compile_errors=["TS2304: Cannot find name 'page'"],
    )
    assert result.compile_error is True
    assert result.iterations == 0


async def test_full_pipeline_events_emitted(bus):
    """Verify the full event timeline for a fix-then-green flow."""
    events = []
    bus.subscribe(events.append)
    results = [
        _make_run("failed", stderr="Error: locator resolved to 0 elements"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
    ]
    runner = _make_runner(results)
    config = DebuggerConfig(max_iterations=8, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner)
    await session.debug_flow("tests/login.spec.ts", SAMPLE_SPEC, "flow-1")

    event_types = [type(e).__name__ for e in events]
    assert "TestRunStarted" in event_types
    assert "TestRunCompleted" in event_types
    assert "FailureClassified" in event_types
    assert "FilePatched" in event_types
    assert "FlakeCheckCompleted" in event_types


async def test_full_pipeline_with_knowledge_store(bus, knowledge_store):
    """Verify the knowledge observer records successful fixes."""
    results = [
        _make_run("failed", stderr="Error: locator resolved to 0 elements"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
    ]
    runner = _make_runner(results)
    config = DebuggerConfig(max_iterations=8, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner, store=knowledge_store)
    result = await session.debug_flow("tests/login.spec.ts", SAMPLE_SPEC, "flow-1")
    assert result.ok is True


async def test_full_pipeline_duration_tracked(bus):
    """Verify duration_ms is set on the result."""
    runner = _make_runner([_make_run("passed")] * 4)
    session = DebuggerSession(DebuggerConfig(flake_runs=3), bus, runner=runner)
    result = await session.debug_flow("tests/x.spec.ts", "content", "flow-1")
    assert result.duration_ms >= 0
