"""Tests for vision escalation in DebuggerSession."""

from collections.abc import Awaitable, Callable

from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.debugger.vision import StubVisionClassifier
from e2e_agent.enums import FailureKind
from e2e_agent.types import ClassifiedFailure


def _make_run(status: str = "passed", stderr: str = "") -> RunResult:
    return RunResult(
        exit_code=0 if status == "passed" else 1,
        stdout="",
        stderr=stderr,
        duration_ms=1000,
        status=status,
    )


def _make_runner(results: list[RunResult]) -> Callable[[str, str], Awaitable[RunResult]]:
    calls: list[int] = [0]

    async def runner(spec_path: str, spec_content: str) -> RunResult:
        idx = min(calls[0], len(results) - 1)
        calls[0] += 1
        return results[idx]

    return runner


async def test_vision_called_on_unknown_classification(bus):
    """When classifier returns unknown, vision should be called."""
    runs = [
        _make_run("failed", stderr="some completely unrecognizable error"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
    ]
    runner = _make_runner(runs)
    vision_result = ClassifiedFailure(
        kind=FailureKind.AUTH_INVALID,
        confidence=0.85,
        rationale="vision identified login redirect",
        suggested_fix="refresh_auth",
    )
    vision = StubVisionClassifier(fixed_response=vision_result)
    config = DebuggerConfig(max_iterations=3, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner, vision=vision)
    await session.debug_flow("tests/x.spec.ts", "content", "flow-1")
    assert vision.call_count >= 1


async def test_vision_not_called_on_high_confidence(bus):
    """When classifier returns high confidence, vision should not be called."""
    runs = [
        _make_run("failed", stderr="Error: locator resolved to 0 elements"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
    ]
    runner = _make_runner(runs)
    vision = StubVisionClassifier()
    config = DebuggerConfig(max_iterations=3, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner, vision=vision)
    await session.debug_flow("tests/x.spec.ts", "content", "flow-1")
    assert vision.call_count == 0


async def test_session_works_without_vision(bus):
    """Vision is optional; session works without it."""
    runs = [_make_run("passed")] * 4
    runner = _make_runner(runs)
    config = DebuggerConfig(flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner)
    result = await session.debug_flow("tests/x.spec.ts", "content", "flow-1")
    assert result.ok is True
