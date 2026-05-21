import time

from e2e_agent.events import (
    Event,
    JobCompleted,
    JobFailed,
    JobStarted,
    new_event_id,
)


def test_new_event_id_is_string() -> None:
    eid = new_event_id()
    assert isinstance(eid, str)
    assert len(eid) == 26  # ULID canonical length


def test_new_event_ids_are_sortable_by_time() -> None:
    a = new_event_id()
    time.sleep(0.002)
    b = new_event_id()
    assert a < b   # ULIDs sort lexicographically by time prefix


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
        event_id="x", seq=2, parent_event_id=None, job_id="job_1",
        flow_id=None, subagent="coordinator", timestamp=0.0, level="info",
        status="success",
        result_count=3,
        total_usd=0.42,
    )
    assert ev.status == "success"
    assert ev.result_count == 3


def test_job_failed_has_reason() -> None:
    ev = JobFailed(
        event_id="x", seq=3, parent_event_id=None, job_id="job_1",
        flow_id=None, subagent="coordinator", timestamp=0.0, level="error",
        reason="indexer_unrecoverable",
        error="couldn't parse routes",
    )
    assert ev.reason == "indexer_unrecoverable"
