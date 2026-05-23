"""Tests for repair-specific events."""

from e2e_agent.events import Event, RepairStarted


def test_repair_started_is_event():
    assert issubclass(RepairStarted, Event)


def test_repair_started_fields():
    e = RepairStarted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-1",
        subagent="coordinator",
        timestamp=0.0,
        level="info",
        spec_path="tests/e2e/login/login.spec.ts",
        target_count=3,
    )
    assert e.spec_path == "tests/e2e/login/login.spec.ts"
    assert e.target_count == 3


def test_repair_started_defaults():
    e = RepairStarted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="coordinator",
        timestamp=0.0,
        level="info",
    )
    assert e.spec_path == ""
    assert e.target_count == 0


def test_repair_started_emittable(bus):
    events = []
    bus.subscribe(events.append)
    bus.emit(
        RepairStarted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            spec_path="tests/x.spec.ts",
            target_count=1,
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], RepairStarted)
    assert events[0].seq > 0
