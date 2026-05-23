"""Tests for progress tracker: infinite loop and progression detection."""

from e2e_agent.debugger.progress import has_progressed, is_infinite_loop
from e2e_agent.debugger.types import IterationRecord, RunResult
from e2e_agent.enums import FailureKind
from e2e_agent.types import ClassifiedFailure


def _make_record(kind: FailureKind | None = None) -> IterationRecord:
    run = RunResult(exit_code=1, stdout="", stderr="", duration_ms=100, status="failed")
    cls = (
        ClassifiedFailure(kind=kind, confidence=0.9, rationale="test", suggested_fix="none")
        if kind is not None
        else None
    )
    return IterationRecord(iteration=0, run_result=run, classification=cls)


# --- is_infinite_loop ---


def test_infinite_loop_empty_history():
    assert is_infinite_loop([]) is False


def test_infinite_loop_short_history():
    history = [_make_record(FailureKind.TIMING), _make_record(FailureKind.TIMING)]
    assert is_infinite_loop(history) is False


def test_infinite_loop_same_kind_three_times():
    history = [
        _make_record(FailureKind.TIMING),
        _make_record(FailureKind.TIMING),
        _make_record(FailureKind.TIMING),
    ]
    assert is_infinite_loop(history) is True


def test_infinite_loop_different_kinds():
    history = [
        _make_record(FailureKind.TIMING),
        _make_record(FailureKind.SELECTOR_NOT_FOUND),
        _make_record(FailureKind.TIMEOUT),
    ]
    assert is_infinite_loop(history) is False


def test_infinite_loop_mixed_then_repeating():
    history = [
        _make_record(FailureKind.SELECTOR_NOT_FOUND),
        _make_record(FailureKind.TIMING),
        _make_record(FailureKind.TIMING),
        _make_record(FailureKind.TIMING),
    ]
    assert is_infinite_loop(history) is True


def test_infinite_loop_none_classification_ignored():
    history = [
        _make_record(None),
        _make_record(FailureKind.TIMING),
        _make_record(FailureKind.TIMING),
    ]
    assert is_infinite_loop(history) is False


def test_infinite_loop_custom_threshold():
    history = [_make_record(FailureKind.TIMING)] * 5
    assert is_infinite_loop(history, threshold=5) is True
    assert is_infinite_loop(history[:4], threshold=5) is False


def test_infinite_loop_only_checks_tail():
    history = [
        _make_record(FailureKind.SELECTOR_NOT_FOUND),
        _make_record(FailureKind.SELECTOR_NOT_FOUND),
        _make_record(FailureKind.TIMING),
        _make_record(FailureKind.TIMING),
        _make_record(FailureKind.TIMING),
    ]
    assert is_infinite_loop(history) is True


# --- has_progressed ---


def test_has_progressed_different_kinds():
    prev = ClassifiedFailure(
        kind=FailureKind.TIMING,
        confidence=0.9,
        rationale="",
        suggested_fix="add_wait",
    )
    curr = ClassifiedFailure(
        kind=FailureKind.SELECTOR_NOT_FOUND,
        confidence=0.8,
        rationale="",
        suggested_fix="selector_swap",
    )
    assert has_progressed(prev, curr) is True


def test_has_progressed_same_kind():
    prev = ClassifiedFailure(
        kind=FailureKind.TIMING,
        confidence=0.9,
        rationale="",
        suggested_fix="add_wait",
    )
    curr = ClassifiedFailure(
        kind=FailureKind.TIMING,
        confidence=0.85,
        rationale="",
        suggested_fix="add_wait",
    )
    assert has_progressed(prev, curr) is False


def test_has_progressed_none_previous():
    curr = ClassifiedFailure(
        kind=FailureKind.TIMING,
        confidence=0.9,
        rationale="",
        suggested_fix="add_wait",
    )
    assert has_progressed(None, curr) is True


def test_has_progressed_none_current():
    prev = ClassifiedFailure(
        kind=FailureKind.TIMING,
        confidence=0.9,
        rationale="",
        suggested_fix="add_wait",
    )
    assert has_progressed(prev, None) is True


def test_has_progressed_both_none():
    assert has_progressed(None, None) is True
