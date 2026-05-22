"""Tests for Author event types."""

from e2e_agent.events import (
    DraftCompleted,
    DraftFailed,
    DraftStarted,
    DraftValidationRun,
    Event,
)


def test_draft_started_is_event():
    assert issubclass(DraftStarted, Event)


def test_draft_started_fields():
    e = DraftStarted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-1",
        subagent="author",
        timestamp=0.0,
        level="info",
        mode="new",
    )
    assert e.flow_id == "flow-1"
    assert e.mode == "new"
    assert e.subagent == "author"


def test_draft_started_defaults():
    e = DraftStarted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="author",
        timestamp=0.0,
        level="info",
    )
    assert e.mode == "new"


def test_draft_completed_is_event():
    assert issubclass(DraftCompleted, Event)


def test_draft_completed_fields():
    e = DraftCompleted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-1",
        subagent="author",
        timestamp=0.0,
        level="info",
        path="tests/home/home.spec.ts",
        selectors_count=3,
        assertions_count=2,
    )
    assert e.path == "tests/home/home.spec.ts"
    assert e.selectors_count == 3
    assert e.assertions_count == 2


def test_draft_failed_is_event():
    assert issubclass(DraftFailed, Event)


def test_draft_failed_fields():
    e = DraftFailed(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-1",
        subagent="author",
        timestamp=0.0,
        level="error",
        reason="file_conflict",
    )
    assert e.reason == "file_conflict"


def test_draft_validation_run_fields():
    e = DraftValidationRun(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-1",
        subagent="author",
        timestamp=0.0,
        level="info",
        attempt=2,
        typecheck_ok=True,
        lint_ok=False,
    )
    assert e.attempt == 2
    assert e.typecheck_ok is True
    assert e.lint_ok is False


def test_draft_validation_run_defaults():
    e = DraftValidationRun(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="author",
        timestamp=0.0,
        level="info",
    )
    assert e.attempt == 0
    assert e.typecheck_ok is False
    assert e.lint_ok is False


def test_draft_started_emittable(bus):
    events = []
    bus.subscribe(events.append)
    bus.emit(
        DraftStarted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="f1",
            subagent="author",
            timestamp=0.0,
            level="info",
            mode="repair",
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], DraftStarted)
    assert events[0].seq > 0
    assert len(events[0].event_id) == 26


def test_draft_completed_emittable(bus):
    events = []
    bus.subscribe(events.append)
    bus.emit(
        DraftCompleted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="f1",
            subagent="author",
            timestamp=0.0,
            level="info",
            path="tests/home/home.spec.ts",
            selectors_count=2,
            assertions_count=1,
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], DraftCompleted)
    assert events[0].path == "tests/home/home.spec.ts"
