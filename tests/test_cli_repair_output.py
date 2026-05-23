"""Tests for CLI output formatting of repair events."""

from e2e_agent.cli.output import format_event_human, format_event_json, is_surface_event
from e2e_agent.events import RepairStarted


def _make_repair_started():
    return RepairStarted(
        event_id="01HXYZ",
        seq=5,
        parent_event_id=None,
        job_id="j1",
        flow_id=None,
        subagent="coordinator",
        timestamp=1716480000.0,
        level="info",
        spec_path="tests/e2e/login/login.spec.ts",
        target_count=3,
    )


def test_repair_started_is_surface_event():
    event = _make_repair_started()
    assert is_surface_event(event) is True


def test_repair_started_human_format():
    event = _make_repair_started()
    output = format_event_human(event)
    assert "repair" in output.lower() or "Repair" in output
    assert "login.spec.ts" in output


def test_repair_started_json_format():
    event = _make_repair_started()
    output = format_event_json(event)
    assert '"RepairStarted"' in output or '"repair_started"' in output.lower()
    assert "login.spec.ts" in output
