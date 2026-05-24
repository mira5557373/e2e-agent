"""Tests for P4-M3 event types: CostUpdate, FileDiff, enhanced FailureClassified."""

from e2e_agent.events import (
    CostUpdate,
    EventBus,
    FailureClassified,
    FileDiff,
    new_event_id,
)


def _base(bus: EventBus, **kw):
    return {
        "event_id": new_event_id(),
        "seq": 0,
        "parent_event_id": None,
        "job_id": bus.job_id,
        "flow_id": None,
        "subagent": None,
        "timestamp": 0.0,
        "level": "info",
        **kw,
    }


class TestCostUpdate:
    def test_fields(self):
        bus = EventBus(job_id="j1")
        ev = CostUpdate(
            **_base(bus),
            total_usd=1.23,
            total_tokens=4500,
            breakdown={
                "author": {"usd": 0.80, "tokens": 3000},
                "debugger": {"usd": 0.43, "tokens": 1500},
            },
        )
        assert ev.total_usd == 1.23
        assert ev.total_tokens == 4500
        assert ev.breakdown["author"]["usd"] == 0.80

    def test_defaults(self):
        bus = EventBus(job_id="j1")
        ev = CostUpdate(**_base(bus))
        assert ev.total_usd == 0.0
        assert ev.total_tokens == 0
        assert ev.breakdown == {}

    def test_emit_via_bus(self):
        bus = EventBus(job_id="j1")
        ev = bus.emit(CostUpdate(**_base(bus), total_usd=0.50, total_tokens=2000, breakdown={}))
        assert ev.seq > 0
        assert ev.job_id == "j1"


class TestFileDiff:
    def test_fields(self):
        bus = EventBus(job_id="j1")
        ev = FileDiff(
            **_base(bus),
            path="tests/login.spec.ts",
            artifact_url="https://s3.example.com/diff.json",
        )
        assert ev.path == "tests/login.spec.ts"
        assert ev.artifact_url == "https://s3.example.com/diff.json"

    def test_defaults(self):
        bus = EventBus(job_id="j1")
        ev = FileDiff(**_base(bus))
        assert ev.path == ""
        assert ev.artifact_url == ""


class TestFailureClassifiedEnhanced:
    def test_new_optional_fields(self):
        bus = EventBus(job_id="j1")
        ev = FailureClassified(
            **_base(bus),
            top_kind="selector_not_found",
            top_confidence=0.92,
            total_classifications=3,
            screenshot_url="https://s3.example.com/screenshot.png",
            fix_summary="Changed selector from .btn to role=button",
            trace_url="https://s3.example.com/trace.zip",
        )
        assert ev.screenshot_url == "https://s3.example.com/screenshot.png"
        assert ev.fix_summary == "Changed selector from .btn to role=button"
        assert ev.trace_url == "https://s3.example.com/trace.zip"

    def test_new_fields_default_to_none(self):
        bus = EventBus(job_id="j1")
        ev = FailureClassified(**_base(bus))
        assert ev.screenshot_url is None
        assert ev.fix_summary is None
        assert ev.trace_url is None
