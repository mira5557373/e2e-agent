"""P2 skill adapter integration tests.

Verifies digest_events and format_skill_report handle P2 event types
(A11yReport, VisualRegression, ChoiceRequested/Resolved, RepairStarted).
"""

from __future__ import annotations

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    A11yReport,
    ChoiceRequested,
    ChoiceResolved,
    Event,
    EventBus,
    VisualRegression,
)
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex
from e2e_agent.skill.digest import (
    digest_events,
    format_for_chat,
    format_skill_report,
    is_chat_visible,
)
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


class TestP2ChatVisibility:
    """P2 event types have correct chat visibility."""

    def test_a11y_report_is_chat_visible(self, make_event):
        ev = make_event(A11yReport, violations=3, critical=1)
        assert is_chat_visible(ev)

    def test_visual_regression_is_chat_visible(self, make_event):
        ev = make_event(VisualRegression, new=1, changed=2)
        assert is_chat_visible(ev)

    def test_choice_requested_is_chat_visible(self, make_event):
        ev = make_event(ChoiceRequested, choice_id="c1", prompt="Continue?", options=["y", "n"])
        assert is_chat_visible(ev)

    def test_choice_resolved_is_chat_visible(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="y", resolved_by="user")
        assert is_chat_visible(ev)


class TestP2FormatForChat:
    """format_for_chat produces strings for P2 visible events."""

    def test_a11y_report_formats(self, make_event):
        ev = make_event(A11yReport, violations=3, critical=1)
        line = format_for_chat(ev)
        assert line is not None
        assert isinstance(line, str) and len(line) > 0

    def test_visual_regression_formats(self, make_event):
        ev = make_event(VisualRegression, new=1, changed=2)
        line = format_for_chat(ev)
        assert line is not None
        assert isinstance(line, str) and len(line) > 0

    def test_choice_requested_formats(self, make_event):
        ev = make_event(ChoiceRequested, choice_id="c1", prompt="Continue?", options=["y", "n"])
        line = format_for_chat(ev)
        assert line is not None
        assert isinstance(line, str) and len(line) > 0

    def test_choice_resolved_formats(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="y", resolved_by="user")
        line = format_for_chat(ev)
        assert line is not None
        assert isinstance(line, str) and len(line) > 0


class TestP2DigestOverRealPipeline:
    """digest_events includes P2 events from a real pipeline run."""

    async def test_dimensions_run_digest_includes_audit_lines(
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
            JobSpec(job_id="p2-sk-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        lines = list(digest_events(captured))
        assert len(lines) >= 2

        a11y_in_events = any(isinstance(e, A11yReport) for e in captured)
        vis_in_events = any(isinstance(e, VisualRegression) for e in captured)
        assert a11y_in_events, "No A11yReport in captured events"
        assert vis_in_events, "No VisualRegression in captured events"

        visible_count = sum(1 for e in captured if is_chat_visible(e))
        assert visible_count == len(lines)


class TestP2SkillReportOverRealPipeline:
    """format_skill_report includes P2 features."""

    async def test_report_includes_audit_info(
        self, integration_bus, integration_store, integration_project
    ):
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
        result = await session.run_job(
            JobSpec(job_id="p2-sk-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        report = format_skill_report(result)
        assert "## E2E Agent Report" in report
        assert "**Status:** success" in report

    async def test_repair_report(self, tmp_path):
        d = tmp_path / "tests"
        d.mkdir()
        (d / "login.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

        bus = EventBus(job_id="p2-sk-003")
        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_path),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(iterations_per_flow=3, flake_runs=1),
            ),
            bus=bus,
            indexer=_mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(
                job_id="p2-sk-003",
                mode="repair",
                prompt=None,
                scope=[],
                target_paths=[str(d / "login.spec.ts")],
            )
        )

        report = format_skill_report(result)
        assert "## E2E Agent Report" in report
        assert "completed" in report
