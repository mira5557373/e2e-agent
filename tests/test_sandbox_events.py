"""Tests for sandbox event types (spec §7.2, §9.4)."""

from e2e_agent.events import (
    Event,
    EventBus,
    PullRequestOpened,
    SandboxAllocated,
    SandboxCrashed,
    SandboxReleased,
)


def _make(cls, **kwargs):
    base = dict(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id=None,
        subagent="coordinator",
        timestamp=1.0,
        level="info",
    )
    base.update(kwargs)
    return cls(**base)


class TestSandboxAllocated:
    def test_fields(self):
        evt = _make(SandboxAllocated, sandbox_id="sb-1", region="us-east-1")
        assert evt.sandbox_id == "sb-1"
        assert evt.region == "us-east-1"

    def test_inherits_event(self):
        evt = _make(SandboxAllocated)
        assert isinstance(evt, Event)

    def test_defaults(self):
        evt = _make(SandboxAllocated)
        assert evt.sandbox_id == ""
        assert evt.region == ""


class TestSandboxReleased:
    def test_fields(self):
        evt = _make(SandboxReleased, sandbox_id="sb-2")
        assert evt.sandbox_id == "sb-2"
        assert isinstance(evt, Event)


class TestSandboxCrashed:
    def test_fields(self):
        evt = _make(SandboxCrashed, sandbox_id="sb-3", reason="heartbeat timeout")
        assert evt.sandbox_id == "sb-3"
        assert evt.reason == "heartbeat timeout"
        assert isinstance(evt, Event)


class TestPullRequestOpened:
    def test_fields(self):
        evt = _make(PullRequestOpened, url="https://github.com/o/r/pull/42", number=42)
        assert evt.url == "https://github.com/o/r/pull/42"
        assert evt.number == 42
        assert isinstance(evt, Event)


class TestSandboxEventsOnBus:
    def test_sandbox_allocated_emits(self):
        bus = EventBus(job_id="j1")
        collected = []
        bus.subscribe(collected.append)
        bus.emit(_make(SandboxAllocated, sandbox_id="sb-1", region="local"))
        assert len(collected) == 1
        assert isinstance(collected[0], SandboxAllocated)
        assert collected[0].sandbox_id == "sb-1"
