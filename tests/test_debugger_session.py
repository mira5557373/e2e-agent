"""Tests for DebuggerSession orchestrator."""

from collections.abc import Awaitable, Callable

from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, DebuggerResult, RunResult
from e2e_agent.enums import FailureKind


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
    "    await page.getByRole('button', { name: /submit/i }).click();\n"
    "    await expect(page).toHaveURL(/dashboard/);\n"
    "  });\n"
    "});\n"
)


# --- Green path ---


async def test_green_on_first_run(bus):
    runner = _make_runner([_make_run("passed")] * 4)
    config = DebuggerConfig(flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner)
    result = await session.debug_flow("tests/login.spec.ts", SAMPLE_SPEC, "flow-1")
    assert result.ok is True
    assert result.status == "green"
    assert result.iterations == 1
    assert result.flake_runs_passed == 3
    assert result.final_content == SAMPLE_SPEC
    assert result.final_path == "tests/login.spec.ts"


async def test_green_returns_debugger_result(bus):
    runner = _make_runner([_make_run("passed")] * 4)
    session = DebuggerSession(DebuggerConfig(), bus, runner=runner)
    result = await session.debug_flow("tests/x.spec.ts", "content", "flow-1")
    assert isinstance(result, DebuggerResult)
    assert result.compile_error is False
    assert result.abandon_reason is None


# --- Fix iteration ---


async def test_green_after_one_fix(bus):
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


async def test_green_after_two_fixes(bus):
    results = [
        _make_run("failed", stderr="Error: locator resolved to 0 elements"),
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
    assert result.status == "green"
    assert result.iterations == 3


async def test_content_updated_after_fix(bus):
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
    assert result.final_content != SAMPLE_SPEC
    assert "getByTestId" in result.final_content


# --- Abandon: infinite loop ---


async def test_abandon_infinite_loop(bus):
    results = [
        _make_run("failed", stderr="500 Internal Server Error"),
    ] * 10
    runner = _make_runner(results)
    config = DebuggerConfig(max_iterations=8, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner)
    result = await session.debug_flow("tests/login.spec.ts", SAMPLE_SPEC, "flow-1")
    assert result.ok is False
    assert result.status == "abandoned"
    assert result.abandon_reason == "infinite_loop"


# --- Abandon: max iterations ---


async def test_red_max_iterations(bus):
    results = []
    errors = [
        "Error: locator resolved to 0 elements",
        "element is not yet attached to the DOM",
        "Error: locator resolved to 0 elements",
        "element is not yet attached to the DOM",
        "Error: locator resolved to 0 elements",
        "element is not yet attached to the DOM",
        "Error: locator resolved to 0 elements",
        "element is not yet attached to the DOM",
    ]
    for err in errors:
        results.append(_make_run("failed", stderr=err))
    runner = _make_runner(results)
    config = DebuggerConfig(max_iterations=8, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner)
    result = await session.debug_flow("tests/login.spec.ts", SAMPLE_SPEC, "flow-1")
    assert result.ok is False
    assert result.status == "red"
    assert result.abandon_reason == "max_iterations_exhausted"
    assert result.iterations == 8


# --- Iteration history ---


async def test_iteration_history_recorded(bus):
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
    assert len(result.iteration_history) == 2
    assert result.iteration_history[0].classification is not None
    assert result.iteration_history[0].classification.kind == FailureKind.SELECTOR_NOT_FOUND
