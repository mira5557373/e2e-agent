"""Tests for audit event types (spec section 7.2)."""

from e2e_agent.events import (
    A11yReport,
    Event,
    EventBus,
    LighthouseReport,
    VisualRegression,
)


def _bus() -> EventBus:
    return EventBus(job_id="test-job")


# --- A11yReport ---


def test_a11y_report_is_event():
    assert issubclass(A11yReport, Event)


def test_a11y_report_fields():
    e = A11yReport(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id="f1",
        subagent="debugger",
        timestamp=0.0,
        level="info",
        violations=3,
        critical=1,
        link="https://example.com/report",
    )
    assert e.violations == 3
    assert e.critical == 1
    assert e.link == "https://example.com/report"


def test_a11y_report_defaults():
    e = A11yReport(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent=None,
        timestamp=0.0,
        level="info",
    )
    assert e.violations == 0
    assert e.critical == 0
    assert e.link == ""


def test_a11y_report_emittable():
    bus = _bus()
    events = []
    bus.subscribe(events.append)
    e = bus.emit(
        A11yReport(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="f1",
            subagent="debugger",
            timestamp=0.0,
            level="info",
            violations=2,
            critical=0,
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], A11yReport)
    assert e.seq == 1


# --- VisualRegression ---


def test_visual_regression_is_event():
    assert issubclass(VisualRegression, Event)


def test_visual_regression_fields():
    e = VisualRegression(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id="f1",
        subagent="debugger",
        timestamp=0.0,
        level="warn",
        new=2,
        changed=1,
        link="https://example.com/diffs",
    )
    assert e.new == 2
    assert e.changed == 1
    assert e.link == "https://example.com/diffs"


def test_visual_regression_defaults():
    e = VisualRegression(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent=None,
        timestamp=0.0,
        level="info",
    )
    assert e.new == 0
    assert e.changed == 0
    assert e.link == ""


def test_visual_regression_emittable():
    bus = _bus()
    events = []
    bus.subscribe(events.append)
    bus.emit(
        VisualRegression(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="f1",
            subagent="debugger",
            timestamp=0.0,
            level="warn",
            new=1,
            changed=0,
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], VisualRegression)


# --- LighthouseReport ---


def test_lighthouse_report_is_event():
    assert issubclass(LighthouseReport, Event)


def test_lighthouse_report_fields():
    e = LighthouseReport(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id="f1",
        subagent="debugger",
        timestamp=0.0,
        level="info",
        summary="perf=95, a11y=88",
        link="https://example.com/lh",
    )
    assert e.summary == "perf=95, a11y=88"
    assert e.link == "https://example.com/lh"


def test_lighthouse_report_defaults():
    e = LighthouseReport(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent=None,
        timestamp=0.0,
        level="info",
    )
    assert e.summary == ""
    assert e.link == ""
