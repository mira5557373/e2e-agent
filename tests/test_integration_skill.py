# tests/test_integration_skill.py
"""Integration tests for skill adapter over real pipeline events."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import Event
from e2e_agent.skill.digest import (
    digest_events,
    format_for_chat,
    format_skill_report,
    is_chat_visible,
)
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


class TestDigestOverRealPipeline:
    """digest_events yields chat lines from a real pipeline run."""

    @pytest.mark.asyncio
    async def test_digest_produces_chat_lines(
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
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="int-skill-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        lines = list(digest_events(captured))
        # A green pipeline emits at minimum FlowDiscovered + FlowCompleted + JobCompleted
        assert len(lines) >= 2

        # Verify digest lines contain expected format prefixes from format_for_chat
        text = "\n".join(lines)
        assert "Discovered flow:" in text
        assert "Job success:" in text or "Job partial:" in text

    @pytest.mark.asyncio
    async def test_non_visible_events_filtered(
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
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="int-skill-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        total_events = len(captured)
        visible_events = sum(1 for e in captured if is_chat_visible(e))
        digest_lines = list(digest_events(captured))

        # digest_events yields exactly one line per visible event
        assert visible_events == len(digest_lines)
        # Non-visible events (JobStarted, IndexReady, FlowStarted, etc.) must be filtered
        assert visible_events < total_events


class TestSkillReportOverRealPipeline:
    """format_skill_report produces valid markdown from a real JobResult."""

    @pytest.mark.asyncio
    async def test_report_contains_expected_sections(
        self, integration_bus, integration_store, integration_project
    ):
        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(flake_runs=1, iterations_per_flow=3),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="int-skill-003", mode="run", prompt=None, scope=[], target_paths=[])
        )

        report = format_skill_report(result)
        assert "## E2E Agent Report" in report
        assert "**Status:** success" in report
        assert "discovered" in report
        assert "completed" in report
        assert "[PASS]" in report
        assert "**Duration:**" in report

    @pytest.mark.asyncio
    async def test_every_visible_event_formats(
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
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="int-skill-004", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            if is_chat_visible(event):
                line = format_for_chat(event)
                assert line is not None, f"Visible event {type(event).__name__} returned None"
                assert isinstance(line, str)
                assert len(line) > 0
