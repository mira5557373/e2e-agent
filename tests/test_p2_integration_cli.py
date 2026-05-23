"""P2 CLI output formatting integration tests.

Verifies all P2 surface events (RepairStarted, ChoiceRequested, ChoiceResolved,
A11yReport, VisualRegression, LighthouseReport) produce valid human and JSON output.
"""

from __future__ import annotations

import json

from e2e_agent.author.types import ValidationResult
from e2e_agent.cli.output import format_event_human, format_event_json, is_surface_event
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    A11yReport,
    ChoiceRequested,
    ChoiceResolved,
    Event,
    LighthouseReport,
    RepairStarted,
    VisualRegression,
)
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex
from e2e_agent.types import BudgetConfig, JobSpec

BROKEN_SPEC = (
    "import { test, expect } from '@playwright/test';\n"
    "test('login', async ({ page }) => {\n"
    "  await page.goto('/login');\n"
    "});\n"
)


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


async def _mock_indexer(root, store, bus):
    return ProjectIndex(framework=FrameworkFingerprint(name="generic"))


class TestP2SurfaceEventClassification:
    """All P2 event types handled by the surface event filter."""

    def test_repair_started_is_surface(self, make_event):
        ev = make_event(RepairStarted, spec_path="tests/login.spec.ts", target_count=2)
        assert is_surface_event(ev)

    def test_choice_requested_is_surface(self, make_event):
        ev = make_event(
            ChoiceRequested,
            choice_id="c1",
            prompt="Budget overrun",
            options=["stop", "continue"],
        )
        assert is_surface_event(ev)

    def test_choice_resolved_is_surface(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="continue", resolved_by="user")
        assert is_surface_event(ev)

    def test_a11y_report_is_surface(self, make_event):
        ev = make_event(A11yReport, violations=3, critical=1)
        assert is_surface_event(ev)

    def test_visual_regression_is_surface(self, make_event):
        ev = make_event(VisualRegression, new=1, changed=2)
        assert is_surface_event(ev)

    def test_lighthouse_report_is_surface(self, make_event):
        ev = make_event(LighthouseReport, summary="perf:90 a11y:95")
        assert is_surface_event(ev)

    def test_screencast_frame_not_surface(self, make_event):
        from e2e_agent.events import ScreencastFrame

        ev = make_event(ScreencastFrame, page_id="p1", width=1280, height=720)
        assert not is_surface_event(ev)


class TestP2HumanFormatting:
    """format_event_human produces non-empty strings for all P2 surface events."""

    def test_repair_started_format(self, make_event):
        ev = make_event(RepairStarted, spec_path="tests/login.spec.ts", target_count=2)
        text = format_event_human(ev)
        assert isinstance(text, str) and len(text) > 0
        assert "repair" in text.lower() or "login" in text.lower()

    def test_choice_requested_format(self, make_event):
        ev = make_event(
            ChoiceRequested,
            choice_id="c1",
            prompt="Budget overrun — continue?",
            options=["stop", "continue"],
        )
        text = format_event_human(ev)
        assert isinstance(text, str) and len(text) > 0

    def test_choice_resolved_format(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="continue", resolved_by="user")
        text = format_event_human(ev)
        assert isinstance(text, str) and len(text) > 0

    def test_a11y_report_format(self, make_event):
        ev = make_event(A11yReport, violations=3, critical=1)
        text = format_event_human(ev)
        assert "3 violations" in text or "3" in text

    def test_visual_regression_format(self, make_event):
        ev = make_event(VisualRegression, new=1, changed=2)
        text = format_event_human(ev)
        assert "2 changed" in text or "changed" in text

    def test_lighthouse_format(self, make_event):
        ev = make_event(LighthouseReport, summary="perf:90 a11y:95")
        text = format_event_human(ev)
        assert isinstance(text, str) and len(text) > 0


class TestP2JsonFormatting:
    """format_event_json produces valid JSON for all P2 surface events."""

    def test_repair_started_json(self, make_event):
        ev = make_event(RepairStarted, spec_path="tests/login.spec.ts", target_count=2)
        parsed = json.loads(format_event_json(ev))
        assert parsed["type"] == "RepairStarted"

    def test_a11y_report_json(self, make_event):
        ev = make_event(A11yReport, violations=3, critical=1)
        parsed = json.loads(format_event_json(ev))
        assert parsed["type"] == "A11yReport"

    def test_visual_regression_json(self, make_event):
        ev = make_event(VisualRegression, new=1, changed=2)
        parsed = json.loads(format_event_json(ev))
        assert parsed["type"] == "VisualRegression"

    def test_choice_requested_json(self, make_event):
        ev = make_event(ChoiceRequested, choice_id="c1", prompt="test", options=["a", "b"])
        parsed = json.loads(format_event_json(ev))
        assert parsed["type"] == "ChoiceRequested"


class TestP2CLIOverRealPipeline:
    """CLI format functions work on events from a real P2 pipeline run."""

    async def test_all_p2_surface_events_format_human(
        self, integration_bus, integration_store, integration_project
    ):
        captured: list[Event] = []
        integration_bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(flake_runs=1, iterations_per_flow=3),
                a11y=True,
                visual_regression=True,
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="p2-cli-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            if is_surface_event(event):
                human = format_event_human(event)
                assert isinstance(human, str), f"{type(event).__name__} returned non-str"
                assert len(human) > 0, f"{type(event).__name__} returned empty string"

    async def test_all_p2_surface_events_format_json(
        self, integration_bus, integration_store, integration_project
    ):
        captured: list[Event] = []
        integration_bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(flake_runs=1, iterations_per_flow=3),
                a11y=True,
                visual_regression=True,
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="p2-cli-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            if is_surface_event(event):
                parsed = json.loads(format_event_json(event))
                assert "type" in parsed
                assert parsed["type"] == type(event).__name__
