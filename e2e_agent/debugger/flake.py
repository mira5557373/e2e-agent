"""Flake checker: runs a spec multiple times to detect intermittent failures (spec section 5.3)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from e2e_agent.debugger.types import FlakeResult, RunResult


async def run_flake_check(
    runner: Callable[[str, str], Awaitable[RunResult]],
    spec_path: str,
    spec_content: str,
    *,
    runs: int = 3,
) -> FlakeResult:
    """Run a spec multiple times and return flake check results.

    Returns FlakeResult with total_runs, passed count, and failed RunResults.
    """
    passed = 0
    failed_results: list[RunResult] = []
    for _ in range(runs):
        result = await runner(spec_path, spec_content)
        if result.status == "passed":
            passed += 1
        else:
            failed_results.append(result)
    return FlakeResult(total_runs=runs, passed=passed, failed_results=failed_results)
