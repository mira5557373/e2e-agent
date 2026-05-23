"""Tests for CLI output formatting (JSON-lines + human-readable)."""

from __future__ import annotations

import json

from e2e_agent.cli.output import format_event_json
from e2e_agent.events import (
    Event,
    IndexReady,
    JobCompleted,
    JobFailed,
    JobStarted,
)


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
