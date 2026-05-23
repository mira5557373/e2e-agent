"""Tests for Debugger event types."""

from e2e_agent.events import (
    Event,
    FailureClassified,
    FilePatched,
    FlakeCheckCompleted,
    TestRunCompleted,
    TestRunStarted,
)


def test_test_run_started_is_event():
    assert issubclass(TestRunStarted, Event)


def test_test_run_started_fields():
    e = TestRunStarted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-1",
        subagent="debugger",
        timestamp=0.0,
        level="info",
        spec_path="tests/login/login.spec.ts",
    )
    assert e.spec_path == "tests/login/login.spec.ts"
    assert e.subagent == "debugger"


def test_test_run_started_defaults():
    e = TestRunStarted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="debugger",
        timestamp=0.0,
        level="info",
    )
    assert e.spec_path == ""


def test_test_run_completed_is_event():
    assert issubclass(TestRunCompleted, Event)


def test_test_run_completed_fields():
    e = TestRunCompleted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-1",
        subagent="debugger",
        timestamp=0.0,
        level="info",
        spec_path="tests/login/login.spec.ts",
        status="failed",
        duration_ms=5000,
        exit_code=1,
    )
    assert e.spec_path == "tests/login/login.spec.ts"
    assert e.status == "failed"
    assert e.duration_ms == 5000
    assert e.exit_code == 1


def test_test_run_completed_defaults():
    e = TestRunCompleted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="debugger",
        timestamp=0.0,
        level="info",
    )
    assert e.spec_path == ""
    assert e.status == ""
    assert e.duration_ms == 0
    assert e.exit_code == 0


def test_flake_check_completed_is_event():
    assert issubclass(FlakeCheckCompleted, Event)


def test_flake_check_completed_fields():
    e = FlakeCheckCompleted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-1",
        subagent="debugger",
        timestamp=0.0,
        level="info",
        spec_path="tests/login/login.spec.ts",
        runs=3,
        passed=3,
    )
    assert e.runs == 3
    assert e.passed == 3


def test_failure_classified_is_event():
    assert issubclass(FailureClassified, Event)


def test_failure_classified_fields():
    e = FailureClassified(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-1",
        subagent="debugger",
        timestamp=0.0,
        level="warn",
        top_kind="selector_not_found",
        top_confidence=0.92,
        total_classifications=3,
    )
    assert e.top_kind == "selector_not_found"
    assert e.top_confidence == 0.92
    assert e.total_classifications == 3


def test_failure_classified_defaults():
    e = FailureClassified(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="debugger",
        timestamp=0.0,
        level="warn",
    )
    assert e.top_kind == ""
    assert e.top_confidence == 0.0
    assert e.total_classifications == 0


def test_file_patched_is_event():
    assert issubclass(FilePatched, Event)


def test_file_patched_fields():
    e = FilePatched(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-1",
        subagent="debugger",
        timestamp=0.0,
        level="info",
        path="tests/login/login.spec.ts",
        description="swap selector to testid",
    )
    assert e.path == "tests/login/login.spec.ts"
    assert e.description == "swap selector to testid"


def test_test_run_started_emittable(bus):
    events = []
    bus.subscribe(events.append)
    bus.emit(
        TestRunStarted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="f1",
            subagent="debugger",
            timestamp=0.0,
            level="info",
            spec_path="tests/x.spec.ts",
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], TestRunStarted)
    assert events[0].seq > 0
    assert len(events[0].event_id) == 26


def test_test_run_completed_emittable(bus):
    events = []
    bus.subscribe(events.append)
    bus.emit(
        TestRunCompleted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="f1",
            subagent="debugger",
            timestamp=0.0,
            level="info",
            spec_path="tests/x.spec.ts",
            status="passed",
            duration_ms=3000,
            exit_code=0,
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], TestRunCompleted)


def test_flake_check_completed_emittable(bus):
    events = []
    bus.subscribe(events.append)
    bus.emit(
        FlakeCheckCompleted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="f1",
            subagent="debugger",
            timestamp=0.0,
            level="info",
            spec_path="tests/x.spec.ts",
            runs=3,
            passed=3,
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], FlakeCheckCompleted)
    assert events[0].passed == 3
