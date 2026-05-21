import time

from e2e_agent.events import Event, new_event_id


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
