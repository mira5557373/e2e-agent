"""Tests for CLI output formatting (JSON-lines + human-readable)."""

from __future__ import annotations

import json

from e2e_agent.cli.output import (
    SURFACE_TYPES,
    format_event_human,
    format_event_json,
    format_job_summary,
    is_surface_event,
)
from e2e_agent.coordinator.types import JobResult
from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    ChoiceRequested,
    ChoiceResolved,
    Event,
    FlowCompleted,
    IndexReady,
    JobCompleted,
    JobFailed,
    JobStarted,
)
from e2e_agent.types import BudgetUsage


def _base_event(**overrides) -> dict:
    defaults = dict(
        event_id="01JTESTID00000000000000000",
        seq=1,
        parent_event_id=None,
        job_id="job_1",
        flow_id=None,
        subagent="coordinator",
        timestamp=1716500000.0,
        level="info",
    )
    defaults.update(overrides)
    return defaults


def test_format_event_json_includes_type():
    ev = JobStarted(**_base_event(), mode="run")
    line = format_event_json(ev)
    parsed = json.loads(line)
    assert parsed["type"] == "JobStarted"


def test_format_event_json_is_single_line():
    ev = JobStarted(**_base_event(), mode="run")
    line = format_event_json(ev)
    assert "\n" not in line


def test_format_event_json_preserves_fields():
    ev = IndexReady(
        **_base_event(seq=3),
        framework="nextjs",
        routes=12,
        components=24,
        endpoints=8,
    )
    parsed = json.loads(format_event_json(ev))
    assert parsed["framework"] == "nextjs"
    assert parsed["routes"] == 12
    assert parsed["seq"] == 3


def test_format_event_json_job_completed():
    ev = JobCompleted(**_base_event(), status="success", result_count=5, total_usd=0.15)
    parsed = json.loads(format_event_json(ev))
    assert parsed["type"] == "JobCompleted"
    assert parsed["status"] == "success"
    assert parsed["result_count"] == 5


def test_format_event_json_job_failed():
    ev = JobFailed(**_base_event(level="error"), reason="indexer", error="boom")
    parsed = json.loads(format_event_json(ev))
    assert parsed["type"] == "JobFailed"
    assert parsed["reason"] == "indexer"


def test_format_event_json_base_event():
    ev = Event(**_base_event())
    parsed = json.loads(format_event_json(ev))
    assert parsed["type"] == "Event"
    assert parsed["job_id"] == "job_1"


# --- Human-readable formatting tests ---


def test_format_event_human_job_started():
    ev = JobStarted(**_base_event(), mode="run")
    text = format_event_human(ev)
    assert "Job started" in text
    assert "run" in text


def test_format_event_human_index_ready():
    ev = IndexReady(**_base_event(), framework="nextjs", routes=12, components=24, endpoints=8)
    text = format_event_human(ev)
    assert "nextjs" in text
    assert "12" in text


def test_format_event_human_job_completed():
    ev = JobCompleted(**_base_event(), status="success", result_count=5, total_usd=0.15)
    text = format_event_human(ev)
    assert "complete" in text.lower()
    assert "5" in text


def test_format_event_human_job_failed():
    ev = JobFailed(**_base_event(level="error"), reason="indexer", error="boom")
    text = format_event_human(ev)
    assert "fail" in text.lower() or "error" in text.lower()


def test_format_event_human_flow_completed():
    ev = FlowCompleted(
        **_base_event(flow_id="flow_1"),
        status="green",
        iterations=3,
        duration_ms=12000,
    )
    text = format_event_human(ev)
    assert "green" in text


def test_format_event_human_budget_warning():
    ev = BudgetWarning(
        **_base_event(level="warn"),
        tokens_used=400_000,
        tokens_limit=500_000,
        wall_seconds=120.0,
        wall_limit_s=1800.0,
    )
    text = format_event_human(ev)
    assert "warning" in text.lower()
    assert "400000" in text or "400,000" in text


def test_format_event_human_budget_exhausted():
    ev = BudgetExhausted(
        **_base_event(level="error"),
        tokens_used=500_000,
        tokens_limit=500_000,
        wall_seconds=300.0,
        wall_limit_s=1800.0,
        reason="tokens",
    )
    text = format_event_human(ev)
    assert "exhausted" in text.lower()
    assert "tokens" in text


def test_format_event_human_generic_event():
    ev = Event(**_base_event())
    text = format_event_human(ev)
    assert "Event" in text
    assert "info" in text


def test_is_surface_event_true_for_job_started():
    ev = JobStarted(**_base_event(), mode="run")
    assert is_surface_event(ev) is True


def test_is_surface_event_false_for_base_event():
    ev = Event(**_base_event())
    assert is_surface_event(ev) is False


def test_surface_types_is_tuple_of_event_subclasses():
    assert isinstance(SURFACE_TYPES, tuple)
    assert all(issubclass(t, Event) for t in SURFACE_TYPES)


def test_format_job_summary_success():
    result = JobResult(
        job_id="j1",
        status="success",
        results=[],
        budget=BudgetUsage(tokens={}, usd={}, wall_seconds=45.2, iterations=3),
        flows_discovered=5,
        flows_completed=5,
        flows_abandoned=0,
        flows_cancelled=0,
        duration_ms=45200,
    )
    text = format_job_summary(result)
    assert "success" in text.lower()
    assert "5" in text


def test_format_job_summary_partial():
    result = JobResult(
        job_id="j2",
        status="partial",
        results=[],
        budget=BudgetUsage(tokens={}, usd={}, wall_seconds=120.0, iterations=8),
        flows_discovered=10,
        flows_completed=7,
        flows_abandoned=2,
        flows_cancelled=1,
        duration_ms=120000,
    )
    text = format_job_summary(result)
    assert "partial" in text.lower()
    assert "abandoned" in text.lower()


def test_format_job_summary_includes_timing():
    result = JobResult(
        job_id="j3",
        status="success",
        results=[],
        budget=BudgetUsage(tokens={}, usd={}, wall_seconds=90.5, iterations=4),
        flows_discovered=2,
        flows_completed=2,
        flows_abandoned=0,
        flows_cancelled=0,
        duration_ms=90500,
    )
    text = format_job_summary(result)
    assert "1m 30s" in text


def test_format_job_summary_includes_usd_cost():
    result = JobResult(
        job_id="j4",
        status="success",
        results=[],
        budget=BudgetUsage(
            tokens={"explorer": 10000},
            usd={"explorer": 0.08, "author": 0.12},
            wall_seconds=30.0,
            iterations=2,
        ),
        flows_discovered=1,
        flows_completed=1,
        flows_abandoned=0,
        flows_cancelled=0,
        duration_ms=30000,
    )
    text = format_job_summary(result)
    assert "$0.20" in text


def test_format_duration_hours():
    from e2e_agent.cli.output import _format_duration

    assert _format_duration(0) == "0s"
    assert _format_duration(5000) == "5s"
    assert _format_duration(90000) == "1m 30s"
    assert _format_duration(3661000) == "1h 1m 1s"


class TestChoiceEventFormatting:
    def test_choice_requested_is_surface_event(self):
        ev = ChoiceRequested(**_base_event(), choice_id="c1", prompt="Pick", options=["a", "b"])
        assert is_surface_event(ev)

    def test_choice_resolved_is_surface_event(self):
        ev = ChoiceResolved(**_base_event(), choice_id="c1", selected="a", resolved_by="user")
        assert is_surface_event(ev)

    def test_format_choice_requested_human(self):
        ev = ChoiceRequested(
            **_base_event(),
            choice_id="c1",
            prompt="Continue?",
            options=["stop", "continue"],
            default="stop",
        )
        out = format_event_human(ev)
        assert "Choice needed" in out
        assert "Continue?" in out
        assert "stop (default)" in out
        assert "continue" in out

    def test_format_choice_resolved_human(self):
        ev = ChoiceResolved(
            **_base_event(),
            choice_id="c1",
            selected="continue",
            resolved_by="user",
        )
        out = format_event_human(ev)
        assert "Choice resolved" in out
        assert "continue" in out
        assert "user" in out

    def test_format_choice_requested_json(self):
        ev = ChoiceRequested(**_base_event(), choice_id="c1", prompt="Pick", options=["a", "b"])
        out = format_event_json(ev)
        assert '"type":"ChoiceRequested"' in out
        assert '"choice_id":"c1"' in out

    def test_format_choice_resolved_json(self):
        ev = ChoiceResolved(**_base_event(), choice_id="c1", selected="a", resolved_by="timeout")
        out = format_event_json(ev)
        assert '"type":"ChoiceResolved"' in out
        assert '"resolved_by":"timeout"' in out
