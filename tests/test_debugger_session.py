"""Tests for DebuggerSession orchestrator."""

from collections.abc import Awaitable, Callable

from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, DebuggerResult, RunResult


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
