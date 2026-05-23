import time

from e2e_agent.events import (
    ChoiceRequested,
    ChoiceResolved,
    Event,
    EventBus,
    IndexerWarning,
    IndexReady,
    JobCompleted,
    JobFailed,
    JobStarted,
    KnowledgeUpdated,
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
    bus.emit_raw(level="info", subagent="coordinator")
    bus.emit_raw(level="info", subagent="coordinator")
    bus.emit_raw(level="info", subagent="coordinator")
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


def test_bus_maybe_redact_preserves_subclass_fields() -> None:
    # _maybe_redact reconstructs the event via dataclasses.replace.
    # Confirm subclass-specific fields (status, result_count, total_usd, mode, reason, error)
    # survive the dict -> redact -> replace round trip intact when no redaction matches.
    bus = EventBus(job_id="job_r", redactor=Redactor(RedactionPolicy()))
    seen: list = []
    bus.subscribe(seen.append)
    bus.emit(
        JobStarted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            mode="repair",
        )
    )
    bus.emit(
        JobCompleted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            status="partial",
            result_count=7,
            total_usd=1.25,
        )
    )
    bus.emit(
        JobFailed(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="error",
            reason="indexer_unrecoverable",
            error="parser blew up",
        )
    )

    assert isinstance(seen[0], JobStarted)
    assert seen[0].mode == "repair"

    assert isinstance(seen[1], JobCompleted)
    assert seen[1].status == "partial"
    assert seen[1].result_count == 7
    assert seen[1].total_usd == 1.25

    assert isinstance(seen[2], JobFailed)
    assert seen[2].reason == "indexer_unrecoverable"
    assert seen[2].error == "parser blew up"


def test_knowledge_updated_event():
    evt = KnowledgeUpdated(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="coordinator",
        timestamp=0.0,
        level="info",
        kind="selector_map",
        keys_changed=["/login#email", "/signup#name"],
    )
    assert evt.kind == "selector_map"
    assert evt.keys_changed == ["/login#email", "/signup#name"]


def test_knowledge_updated_defaults():
    evt = KnowledgeUpdated(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent=None,
        timestamp=0.0,
        level="info",
    )
    assert evt.kind == ""
    assert evt.keys_changed == []


def test_index_ready_event():
    evt = IndexReady(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="coordinator",
        timestamp=0.0,
        level="info",
        framework="nextjs",
        monorepo_layout="turborepo",
        routes=12,
        components=8,
        endpoints=5,
    )
    assert evt.framework == "nextjs"
    assert evt.monorepo_layout == "turborepo"
    assert evt.routes == 12
    assert evt.components == 8
    assert evt.endpoints == 5


def test_index_ready_defaults():
    evt = IndexReady(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent=None,
        timestamp=0.0,
        level="info",
    )
    assert evt.framework == ""
    assert evt.monorepo_layout is None
    assert evt.routes == 0
    assert evt.components == 0
    assert evt.endpoints == 0


def test_indexer_warning_event():
    evt = IndexerWarning(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="coordinator",
        timestamp=0.0,
        level="warn",
        file="app/broken/page.tsx",
        reason="syntax error on line 42",
    )
    assert evt.file == "app/broken/page.tsx"
    assert evt.reason == "syntax error on line 42"


def test_indexer_warning_defaults():
    evt = IndexerWarning(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent=None,
        timestamp=0.0,
        level="warn",
    )
    assert evt.file == ""
    assert evt.reason == ""


class TestChoiceRequested:
    def test_fields(self):
        ev = ChoiceRequested(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            choice_id="c1",
            prompt="Pick a flow",
            options=["login", "checkout", "search"],
            default="login",
            timeout_ms=30_000,
            context="flow_selection",
        )
        assert ev.choice_id == "c1"
        assert ev.prompt == "Pick a flow"
        assert ev.options == ["login", "checkout", "search"]
        assert ev.default == "login"
        assert ev.timeout_ms == 30_000
        assert ev.context == "flow_selection"

    def test_defaults(self):
        ev = ChoiceRequested(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent=None,
            timestamp=0.0,
            level="info",
        )
        assert ev.choice_id == ""
        assert ev.prompt == ""
        assert ev.options == []
        assert ev.default == ""
        assert ev.timeout_ms == 30_000
        assert ev.context == ""

    def test_inherits_event_base(self):
        ev = ChoiceRequested(
            event_id="x",
            seq=1,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=1.0,
            level="info",
        )
        assert ev.schema_version == 1
        assert ev.event_version == 1


class TestChoiceResolved:
    def test_fields(self):
        ev = ChoiceResolved(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            choice_id="c1",
            selected="checkout",
            resolved_by="user",
        )
        assert ev.choice_id == "c1"
        assert ev.selected == "checkout"
        assert ev.resolved_by == "user"

    def test_defaults(self):
        ev = ChoiceResolved(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent=None,
            timestamp=0.0,
            level="info",
        )
        assert ev.choice_id == ""
        assert ev.selected == ""
        assert ev.resolved_by == ""
