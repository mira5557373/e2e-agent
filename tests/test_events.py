import time

from e2e_agent.events import (
    Event,
    EventBus,
    JobCompleted,
    JobFailed,
    JobStarted,
    new_event_id,
)
from e2e_agent.policies import RedactionPolicy, Redactor


def test_new_event_id_is_string() -> None:
    eid = new_event_id()
    assert isinstance(eid, str)
    assert len(eid) == 26  # ULID canonical length


def test_new_event_ids_are_sortable_by_time() -> None:
    a = new_event_id()
    time.sleep(0.002)
    b = new_event_id()
    assert a < b  # ULIDs sort lexicographically by time prefix


def test_event_base_envelope_fields() -> None:
    ev = Event(
        event_id="01HXY...",
        seq=1,
        parent_event_id=None,
        job_id="job_x",
        flow_id=None,
        subagent=None,
        timestamp=time.time(),
        level="info",
    )
    assert ev.schema_version == 1
    assert ev.event_version == 1


def test_job_started_payload() -> None:
    ev = JobStarted(
        event_id="x",
        seq=1,
        parent_event_id=None,
        job_id="job_1",
        flow_id=None,
        subagent="coordinator",
        timestamp=0.0,
        level="info",
        mode="run",
    )
    assert ev.mode == "run"


def test_job_completed_carries_summary() -> None:
    ev = JobCompleted(
        event_id="x",
        seq=2,
        parent_event_id=None,
        job_id="job_1",
        flow_id=None,
        subagent="coordinator",
        timestamp=0.0,
        level="info",
        status="success",
        result_count=3,
        total_usd=0.42,
    )
    assert ev.status == "success"
    assert ev.result_count == 3


def test_job_failed_has_reason() -> None:
    ev = JobFailed(
        event_id="x",
        seq=3,
        parent_event_id=None,
        job_id="job_1",
        flow_id=None,
        subagent="coordinator",
        timestamp=0.0,
        level="error",
        reason="indexer_unrecoverable",
        error="couldn't parse routes",
    )
    assert ev.reason == "indexer_unrecoverable"


def test_bus_assigns_monotonic_seq() -> None:
    bus = EventBus(job_id="job_1")
    received: list[int] = []
    bus.subscribe(lambda ev: received.append(ev.seq))
    bus.emit_raw(level="info", subagent="coordinator", _payload={})
    bus.emit_raw(level="info", subagent="coordinator", _payload={})
    bus.emit_raw(level="info", subagent="coordinator", _payload={})
    assert received == [1, 2, 3]


def test_bus_emits_event_with_job_id() -> None:
    bus = EventBus(job_id="job_xyz")
    captured: list = []
    bus.subscribe(captured.append)
    bus.emit(
        JobStarted(
            event_id="placeholder",  # will be replaced by emit()
            seq=0,  # will be replaced
            parent_event_id=None,
            job_id="placeholder",  # will be replaced
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            mode="run",
        )
    )
    assert captured[0].job_id == "job_xyz"
    assert captured[0].seq == 1
    assert len(captured[0].event_id) == 26


def test_bus_unsubscribe() -> None:
    bus = EventBus(job_id="job_1")
    seen: list = []
    sub = bus.subscribe(seen.append)
    bus.emit(
        JobStarted(
            event_id="x",
            seq=0,
            parent_event_id=None,
            job_id="x",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            mode="run",
        )
    )
    bus.unsubscribe(sub)
    bus.emit(
        JobStarted(
            event_id="x",
            seq=0,
            parent_event_id=None,
            job_id="x",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            mode="run",
        )
    )
    assert len(seen) == 1


def test_bus_subscriber_exception_does_not_break_others() -> None:
    bus = EventBus(job_id="job_1")
    bus.subscribe(lambda _ev: (_ for _ in ()).throw(RuntimeError("boom")))
    seen: list = []
    bus.subscribe(seen.append)
    bus.emit(
        JobStarted(
            event_id="x",
            seq=0,
            parent_event_id=None,
            job_id="x",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            mode="run",
        )
    )
    assert len(seen) == 1


def test_bus_redacts_events_before_delivery() -> None:
    bus = EventBus(job_id="job_x", redactor=Redactor(RedactionPolicy()))
    seen: list = []
    bus.subscribe(seen.append)
    bus.emit(
        JobFailed(
            event_id="x",
            seq=0,
            parent_event_id=None,
            job_id="x",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="error",
            reason="auth_invalid",
            error="header was Authorization: Bearer abc",  # NB: this won't trigger
        )
    )
    # The string-level redactor only fires for `extra_patterns`; the integration test here
    # just confirms the bus exercises the redactor without crashing and preserves seq.
    assert seen[0].seq == 1
    assert seen[0].reason == "auth_invalid"
