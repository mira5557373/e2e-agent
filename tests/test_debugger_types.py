"""Tests for Debugger type construction and defaults."""

from e2e_agent.debugger.types import (
    DebuggerConfig,
    DebuggerResult,
    FixProposal,
    FlakeResult,
    IterationRecord,
    RunResult,
)
from e2e_agent.enums import FailureKind
from e2e_agent.types import ClassifiedFailure


def test_debugger_config_defaults():
    cfg = DebuggerConfig()
    assert cfg.max_iterations == 8
    assert cfg.flake_runs == 3
    assert cfg.per_spec_timeout_s == 300


def test_debugger_config_custom():
    cfg = DebuggerConfig(max_iterations=10, flake_runs=5, per_spec_timeout_s=600)
    assert cfg.max_iterations == 10
    assert cfg.flake_runs == 5
    assert cfg.per_spec_timeout_s == 600


def test_run_result_passed():
    r = RunResult(
        exit_code=0,
        stdout="Tests: 1 passed",
        stderr="",
        duration_ms=3000,
        status="passed",
    )
    assert r.exit_code == 0
    assert r.status == "passed"
    assert r.trace_path is None
    assert r.screenshot_paths == []
    assert r.console_log == []
    assert r.network_log == []


def test_run_result_failed():
    r = RunResult(
        exit_code=1,
        stdout="",
        stderr="Error: locator resolved to 0 elements",
        duration_ms=5000,
        status="failed",
        screenshot_paths=["/tmp/screenshot.png"],
    )
    assert r.exit_code == 1
    assert r.status == "failed"
    assert len(r.screenshot_paths) == 1


def test_run_result_error():
    r = RunResult(
        exit_code=2,
        stdout="",
        stderr="SIGTERM",
        duration_ms=0,
        status="error",
    )
    assert r.status == "error"


def test_fix_proposal_fields():
    fp = FixProposal(
        diff="--- a/test.spec.ts\n+++ b/test.spec.ts\n",
        description="swap selector to testid",
        target_kind=FailureKind.SELECTOR_NOT_FOUND,
        patched_content="patched code",
    )
    assert fp.diff.startswith("---")
    assert fp.target_kind == FailureKind.SELECTOR_NOT_FOUND
    assert fp.patched_content == "patched code"


def test_fix_proposal_empty_diff():
    fp = FixProposal(
        diff="",
        description="no auto-fix for app_error",
        target_kind=FailureKind.APP_ERROR,
        patched_content="same code",
    )
    assert fp.diff == ""


def test_iteration_record_minimal():
    run = RunResult(exit_code=0, stdout="", stderr="", duration_ms=100, status="passed")
    rec = IterationRecord(iteration=0, run_result=run)
    assert rec.iteration == 0
    assert rec.classification is None
    assert rec.fix_applied is None


def test_iteration_record_with_classification():
    run = RunResult(exit_code=1, stdout="", stderr="err", duration_ms=100, status="failed")
    cls = ClassifiedFailure(
        kind=FailureKind.TIMING,
        confidence=0.9,
        rationale="element not ready",
        suggested_fix="add_wait",
    )
    rec = IterationRecord(iteration=1, run_result=run, classification=cls)
    assert rec.classification is not None
    assert rec.classification.kind == FailureKind.TIMING


def test_iteration_record_with_fix():
    run = RunResult(exit_code=1, stdout="", stderr="", duration_ms=100, status="failed")
    fix = FixProposal(
        diff="diff", description="fix", target_kind=FailureKind.TIMING, patched_content="new"
    )
    rec = IterationRecord(iteration=2, run_result=run, fix_applied=fix)
    assert rec.fix_applied is not None


def test_flake_result_all_passed():
    fr = FlakeResult(total_runs=3, passed=3)
    assert fr.total_runs == 3
    assert fr.passed == 3
    assert fr.failed_results == []


def test_flake_result_with_failures():
    fail_run = RunResult(exit_code=1, stdout="", stderr="flaky", duration_ms=100, status="failed")
    fr = FlakeResult(total_runs=3, passed=2, failed_results=[fail_run])
    assert fr.passed == 2
    assert len(fr.failed_results) == 1


def test_debugger_result_green():
    result = DebuggerResult(
        ok=True,
        status="green",
        iterations=1,
        flake_runs_passed=3,
        final_content="test code",
        final_path="tests/login/login.spec.ts",
    )
    assert result.ok is True
    assert result.status == "green"
    assert result.flake_runs_passed == 3
    assert result.failure_summary == []
    assert result.iteration_history == []
    assert result.compile_error is False
    assert result.abandon_reason is None


def test_debugger_result_abandoned():
    cls = ClassifiedFailure(
        kind=FailureKind.APP_ERROR,
        confidence=0.85,
        rationale="500 error",
        suggested_fix="escalate_human",
    )
    result = DebuggerResult(
        ok=False,
        status="abandoned",
        iterations=3,
        failure_summary=[cls],
        abandon_reason="infinite_loop",
    )
    assert result.ok is False
    assert result.status == "abandoned"
    assert result.abandon_reason == "infinite_loop"
    assert len(result.failure_summary) == 1


def test_debugger_result_flaky():
    result = DebuggerResult(
        ok=False,
        status="flaky",
        iterations=2,
        flake_runs_passed=2,
    )
    assert result.status == "flaky"
    assert result.flake_runs_passed == 2


def test_debugger_result_compile_error():
    result = DebuggerResult(
        ok=False,
        status="abandoned",
        iterations=0,
        compile_error=True,
        abandon_reason="compile_error",
    )
    assert result.compile_error is True
    assert result.iterations == 0


def test_debugger_result_defaults():
    result = DebuggerResult(ok=False, status="red", iterations=8)
    assert result.flake_runs_passed == 0
    assert result.final_content is None
    assert result.final_path is None
    assert result.failure_summary == []
    assert result.iteration_history == []
    assert result.compile_error is False
    assert result.abandon_reason is None
    assert result.duration_ms == 0
