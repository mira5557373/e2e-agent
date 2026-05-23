"""Tests for flake checker: runs spec multiple times to detect intermittent failures."""

from collections.abc import Awaitable, Callable

from e2e_agent.debugger.flake import run_flake_check
from e2e_agent.debugger.types import RunResult


def _make_run(status: str = "passed") -> RunResult:
    return RunResult(
        exit_code=0 if status == "passed" else 1,
        stdout="",
        stderr="" if status == "passed" else "fail",
        duration_ms=1000,
        status=status,
    )


def _make_runner(results: list[RunResult]) -> Callable[[str, str], Awaitable[RunResult]]:
    index = 0

    async def runner(spec_path: str, spec_content: str) -> RunResult:
        nonlocal index
        r = results[index % len(results)]
        index += 1
        return r

    return runner


async def test_flake_all_pass():
    runner = _make_runner([_make_run("passed")] * 3)
    result = await run_flake_check(runner, "tests/x.spec.ts", "content", runs=3)
    assert result.total_runs == 3
    assert result.passed == 3
    assert result.failed_results == []


async def test_flake_all_fail():
    runner = _make_runner([_make_run("failed")] * 3)
    result = await run_flake_check(runner, "tests/x.spec.ts", "content", runs=3)
    assert result.total_runs == 3
    assert result.passed == 0
    assert len(result.failed_results) == 3


async def test_flake_mixed_results():
    runner = _make_runner(
        [
            _make_run("passed"),
            _make_run("failed"),
            _make_run("passed"),
        ]
    )
    result = await run_flake_check(runner, "tests/x.spec.ts", "content", runs=3)
    assert result.total_runs == 3
    assert result.passed == 2
    assert len(result.failed_results) == 1


async def test_flake_single_run():
    runner = _make_runner([_make_run("passed")])
    result = await run_flake_check(runner, "tests/x.spec.ts", "content", runs=1)
    assert result.total_runs == 1
    assert result.passed == 1


async def test_flake_five_runs():
    runner = _make_runner(
        [
            _make_run("passed"),
            _make_run("passed"),
            _make_run("failed"),
            _make_run("passed"),
            _make_run("passed"),
        ]
    )
    result = await run_flake_check(runner, "tests/x.spec.ts", "content", runs=5)
    assert result.total_runs == 5
    assert result.passed == 4
    assert len(result.failed_results) == 1


async def test_flake_stores_failed_run_results():
    fail_run = _make_run("failed")
    runner = _make_runner([_make_run("passed"), fail_run, _make_run("passed")])
    result = await run_flake_check(runner, "tests/x.spec.ts", "content", runs=3)
    assert len(result.failed_results) == 1
    assert result.failed_results[0].status == "failed"


async def test_flake_passes_correct_args():
    calls: list[tuple[str, str]] = []

    async def tracking_runner(spec_path: str, spec_content: str) -> RunResult:
        calls.append((spec_path, spec_content))
        return _make_run("passed")

    await run_flake_check(tracking_runner, "tests/x.spec.ts", "my content", runs=3)
    assert len(calls) == 3
    assert all(c == ("tests/x.spec.ts", "my content") for c in calls)
