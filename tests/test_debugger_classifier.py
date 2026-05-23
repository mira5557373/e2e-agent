"""Tests for failure classifier signal extraction and classification."""

from e2e_agent.debugger.classifier import classify, extract_signals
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


# --- classify ---


def test_classify_selector_not_found():
    run = _make_run(stderr="Error: locator resolved to 0 elements")
    result = classify(run)
    assert len(result) >= 1
    assert result[0].kind == FailureKind.SELECTOR_NOT_FOUND
    assert result[0].confidence > 0.5
    assert result[0].suggested_fix == "selector_swap"


def test_classify_selector_ambiguous():
    run = _make_run(stderr="strict mode violation: locator('div') resolved to 5 elements")
    result = classify(run)
    assert result[0].kind == FailureKind.SELECTOR_AMBIGUOUS
    assert result[0].suggested_fix == "selector_swap"


def test_classify_timing():
    run = _make_run(stderr="element is not yet attached to the DOM")
    result = classify(run)
    assert result[0].kind == FailureKind.TIMING
    assert result[0].suggested_fix == "add_wait"


def test_classify_timeout():
    run = _make_run(stderr="Test timeout of 30000ms exceeded")
    result = classify(run)
    assert result[0].kind == FailureKind.TIMEOUT
    assert result[0].suggested_fix == "none"


def test_classify_assertion_mismatch():
    run = _make_run(stderr="expect(received).toHaveURL(/dashboard/)")
    result = classify(run)
    assert result[0].kind == FailureKind.ASSERTION_MISMATCH
    assert result[0].suggested_fix == "none"


def test_classify_app_error():
    run = _make_run(stderr="500 Internal Server Error")
    result = classify(run)
    assert result[0].kind == FailureKind.APP_ERROR
    assert result[0].suggested_fix == "escalate_human"


def test_classify_unknown_when_no_signals():
    run = _make_run(stderr="some random error message")
    result = classify(run)
    assert len(result) == 1
    assert result[0].kind == FailureKind.UNKNOWN
    assert result[0].confidence == 0.0
    assert result[0].suggested_fix == "escalate_human"


def test_classify_top_n_default_3():
    run = _make_run(
        stderr=(
            "Error: locator resolved to 0 elements\n"
            "element is not yet attached to the DOM\n"
            "Test timeout of 30000ms exceeded"
        )
    )
    result = classify(run)
    assert len(result) <= 3


def test_classify_top_n_custom():
    run = _make_run(stderr="Error: locator resolved to 0 elements")
    result = classify(run, top_n=1)
    assert len(result) == 1


def test_classify_sorted_by_confidence():
    run = _make_run(
        stderr=("strict mode violation: locator resolved to 5 elements\nUncaught ReferenceError")
    )
    result = classify(run)
    assert len(result) >= 2
    for i in range(len(result) - 1):
        assert result[i].confidence >= result[i + 1].confidence


def test_classify_rationale_includes_kind():
    run = _make_run(stderr="element is not yet attached to the DOM")
    result = classify(run)
    assert "timing" in result[0].rationale.lower() or "attached" in result[0].rationale.lower()


def test_classify_passed_run_returns_empty():
    run = RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=3000, status="passed")
    result = classify(run)
    assert result == []
