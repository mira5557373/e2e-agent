"""Tests for knowledge observer: records successful (classification, fix) pairs."""

from e2e_agent.debugger.observe import observe_fix
from e2e_agent.debugger.types import FixProposal, RunResult
from e2e_agent.enums import EntryKind, FailureKind
from e2e_agent.types import ClassifiedFailure


def _make_classification(kind: FailureKind) -> ClassifiedFailure:
    return ClassifiedFailure(
        kind=kind,
        confidence=0.9,
        rationale=f"matched {kind.value}",
        suggested_fix="none",
    )


def _make_fix(kind: FailureKind, desc: str = "fix applied") -> FixProposal:
    return FixProposal(
        diff="some diff",
        description=desc,
        target_kind=kind,
        patched_content="new content",
    )


def _make_run(status: str = "failed") -> RunResult:
    return RunResult(
        exit_code=0 if status == "passed" else 1,
        stdout="",
        stderr="",
        duration_ms=1000,
        status=status,
    )


def test_observe_records_on_pass(knowledge_store):
    cls = _make_classification(FailureKind.SELECTOR_NOT_FOUND)
    fix = _make_fix(FailureKind.SELECTOR_NOT_FOUND, "swap to testid")
    next_run = _make_run("passed")
    recorded = observe_fix(cls, fix, next_run, None, knowledge_store, "tests/login.spec.ts")
    assert recorded is True


def test_observe_records_on_different_kind(knowledge_store):
    cls = _make_classification(FailureKind.SELECTOR_NOT_FOUND)
    fix = _make_fix(FailureKind.SELECTOR_NOT_FOUND)
    next_run = _make_run("failed")
    next_cls = _make_classification(FailureKind.TIMING)
    recorded = observe_fix(cls, fix, next_run, next_cls, knowledge_store, "tests/login.spec.ts")
    assert recorded is True


def test_observe_skips_on_same_kind(knowledge_store):
    cls = _make_classification(FailureKind.TIMING)
    fix = _make_fix(FailureKind.TIMING)
    next_run = _make_run("failed")
    next_cls = _make_classification(FailureKind.TIMING)
    recorded = observe_fix(cls, fix, next_run, next_cls, knowledge_store, "tests/x.spec.ts")
    assert recorded is False


def test_observe_writes_selector_map(knowledge_store):
    cls = _make_classification(FailureKind.SELECTOR_NOT_FOUND)
    fix = _make_fix(FailureKind.SELECTOR_NOT_FOUND, "swap to testid")
    next_run = _make_run("passed")
    observe_fix(cls, fix, next_run, None, knowledge_store, "tests/login.spec.ts")
    entry = knowledge_store.get(EntryKind.SELECTOR_MAP, "tests/login.spec.ts")
    assert entry is not None
    assert "learned_fixes" in entry.payload


def test_observe_writes_flaky_notes(knowledge_store):
    cls = _make_classification(FailureKind.TIMING)
    fix = _make_fix(FailureKind.TIMING, "add waitFor")
    next_run = _make_run("passed")
    observe_fix(cls, fix, next_run, None, knowledge_store, "tests/x.spec.ts")
    entry = knowledge_store.get(EntryKind.FLAKY_NOTES, "tests/x.spec.ts")
    assert entry is not None
    assert "notes" in entry.payload


def test_observe_appends_to_existing_selector_map(knowledge_store):
    cls1 = _make_classification(FailureKind.SELECTOR_NOT_FOUND)
    fix1 = _make_fix(FailureKind.SELECTOR_NOT_FOUND, "fix 1")
    observe_fix(cls1, fix1, _make_run("passed"), None, knowledge_store, "tests/x.spec.ts")

    cls2 = _make_classification(FailureKind.SELECTOR_AMBIGUOUS)
    fix2 = _make_fix(FailureKind.SELECTOR_AMBIGUOUS, "fix 2")
    observe_fix(cls2, fix2, _make_run("passed"), None, knowledge_store, "tests/x.spec.ts")

    entry = knowledge_store.get(EntryKind.SELECTOR_MAP, "tests/x.spec.ts")
    assert entry is not None
    assert len(entry.payload["learned_fixes"]) == 2


def test_observe_no_store_returns_false():
    cls = _make_classification(FailureKind.TIMING)
    fix = _make_fix(FailureKind.TIMING)
    next_run = _make_run("passed")
    recorded = observe_fix(cls, fix, next_run, None, None, "tests/x.spec.ts")
    assert recorded is False


def test_observe_app_error_not_recorded(knowledge_store):
    cls = _make_classification(FailureKind.APP_ERROR)
    fix = _make_fix(FailureKind.APP_ERROR)
    next_run = _make_run("passed")
    recorded = observe_fix(cls, fix, next_run, None, knowledge_store, "tests/x.spec.ts")
    assert recorded is False
