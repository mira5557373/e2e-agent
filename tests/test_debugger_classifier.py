"""Tests for failure classifier signal extraction and classification."""

from e2e_agent.debugger.classifier import extract_signals
from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import FailureKind


def _make_run(stderr: str = "", stdout: str = "") -> RunResult:
    return RunResult(exit_code=1, stdout=stdout, stderr=stderr, duration_ms=5000, status="failed")


# --- extract_signals ---


def test_extract_signals_selector_not_found():
    run = _make_run(stderr="Error: locator resolved to 0 elements")
    scores = extract_signals(run)
    assert FailureKind.SELECTOR_NOT_FOUND in scores
    assert scores[FailureKind.SELECTOR_NOT_FOUND] > 0.5


def test_extract_signals_selector_not_found_waiting():
    run = _make_run(stderr="Timed out waiting for locator('button')")
    scores = extract_signals(run)
    assert FailureKind.SELECTOR_NOT_FOUND in scores


def test_extract_signals_selector_ambiguous():
    run = _make_run(stderr="strict mode violation: locator('div') resolved to 5 elements")
    scores = extract_signals(run)
    assert FailureKind.SELECTOR_AMBIGUOUS in scores
    assert scores[FailureKind.SELECTOR_AMBIGUOUS] > 0.8


def test_extract_signals_timing():
    run = _make_run(stderr="element is not yet attached to the DOM")
    scores = extract_signals(run)
    assert FailureKind.TIMING in scores
    assert scores[FailureKind.TIMING] > 0.5


def test_extract_signals_timing_detached():
    run = _make_run(stderr="element is detached from the DOM")
    scores = extract_signals(run)
    assert FailureKind.TIMING in scores


def test_extract_signals_timeout():
    run = _make_run(stderr="Test timeout of 30000ms exceeded")
    scores = extract_signals(run)
    assert FailureKind.TIMEOUT in scores
    assert scores[FailureKind.TIMEOUT] > 0.8


def test_extract_signals_assertion_mismatch():
    run = _make_run(
        stderr='expect(received).toHaveURL(/dashboard/)\nExpected: /dashboard/\nReceived: "/login"'
    )
    scores = extract_signals(run)
    assert FailureKind.ASSERTION_MISMATCH in scores
    assert scores[FailureKind.ASSERTION_MISMATCH] > 0.5


def test_extract_signals_app_error():
    run = _make_run(stderr="page.on('pageerror'): Error: Uncaught ReferenceError")
    scores = extract_signals(run)
    assert FailureKind.APP_ERROR in scores


def test_extract_signals_app_error_500():
    run = _make_run(stderr="500 Internal Server Error")
    scores = extract_signals(run)
    assert FailureKind.APP_ERROR in scores


def test_extract_signals_empty_output():
    run = _make_run(stderr="", stdout="")
    scores = extract_signals(run)
    assert len(scores) == 0


def test_extract_signals_combines_stdout_stderr():
    run = _make_run(
        stdout="strict mode violation: locator resolved to 3 elements",
        stderr="",
    )
    scores = extract_signals(run)
    assert FailureKind.SELECTOR_AMBIGUOUS in scores


def test_extract_signals_multiple_kinds():
    run = _make_run(
        stderr=("Error: locator resolved to 0 elements\nelement is not yet attached to the DOM")
    )
    scores = extract_signals(run)
    assert FailureKind.SELECTOR_NOT_FOUND in scores
    assert FailureKind.TIMING in scores


def test_extract_signals_multiple_patterns_same_kind():
    run = _make_run(stderr=("Error: locator resolved to 0 elements\nwaiting for locator('input')"))
    scores = extract_signals(run)
    assert FailureKind.SELECTOR_NOT_FOUND in scores
    assert scores[FailureKind.SELECTOR_NOT_FOUND] > 0.9
