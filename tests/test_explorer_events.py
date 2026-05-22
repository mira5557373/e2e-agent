"""Tests for Explorer event types."""

from e2e_agent.events import (
    Event,
    FlowDiscovered,
    FlowSkipped,
    FlowsPlanned,
)


def test_flow_discovered_is_event():
    assert issubclass(FlowDiscovered, Event)


def test_flow_discovered_fields():
    e = FlowDiscovered(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-123",
        subagent="explorer",
        timestamp=0.0,
        level="info",
        title="Login flow",
        priority="p0",
        route="/login",
    )
    assert e.flow_id == "flow-123"
    assert e.title == "Login flow"
    assert e.priority == "p0"
    assert e.route == "/login"


def test_flow_discovered_defaults():
    e = FlowDiscovered(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="explorer",
        timestamp=0.0,
        level="info",
    )
    assert e.title == ""
    assert e.priority == ""
    assert e.route == ""


def test_flow_skipped_is_event():
    assert issubclass(FlowSkipped, Event)


def test_flow_skipped_fields():
    e = FlowSkipped(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id=None,
        subagent="explorer",
        timestamp=0.0,
        level="info",
        route="/about",
        reason="already_covered",
    )
    assert e.route == "/about"
    assert e.reason == "already_covered"


def test_flows_planned_is_event():
    assert issubclass(FlowsPlanned, Event)


def test_flows_planned_fields():
    e = FlowsPlanned(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id=None,
        subagent="explorer",
        timestamp=0.0,
        level="info",
        total_discovered=15,
        total_skipped=3,
        p0_count=5,
        p1_count=7,
        p2_count=3,
        routes_explored_pct=0.75,
    )
    assert e.total_discovered == 15
    assert e.total_skipped == 3
    assert e.p0_count == 5
    assert e.p1_count == 7
    assert e.p2_count == 3
    assert e.routes_explored_pct == 0.75


def test_flow_discovered_emittable(bus):
    events = []
    bus.subscribe(events.append)
    bus.emit(
        FlowDiscovered(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="f1",
            subagent="explorer",
            timestamp=0.0,
            level="info",
            title="Test flow",
            priority="p0",
            route="/",
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], FlowDiscovered)
    assert events[0].seq > 0
    assert len(events[0].event_id) == 26


def test_flow_skipped_emittable(bus):
    events = []
    bus.subscribe(events.append)
    bus.emit(
        FlowSkipped(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="explorer",
            timestamp=0.0,
            level="info",
            route="/about",
            reason="duplicate",
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], FlowSkipped)


def test_flows_planned_emittable(bus):
    events = []
    bus.subscribe(events.append)
    bus.emit(
        FlowsPlanned(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="explorer",
            timestamp=0.0,
            level="info",
            total_discovered=5,
            total_skipped=2,
            p0_count=2,
            p1_count=2,
            p2_count=1,
            routes_explored_pct=0.6,
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], FlowsPlanned)
