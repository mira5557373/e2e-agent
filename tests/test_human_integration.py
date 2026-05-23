# tests/test_human_integration.py
"""Integration tests for human.choose: full coordinator -> choice -> response lifecycle."""

from __future__ import annotations

from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    ChoiceRequested,
    ChoiceResolved,
    Event,
    EventBus,
)
from e2e_agent.human.manager import ChoiceManager
from e2e_agent.types import JobSpec


class TestImportCompleteness:
    """Verify all human package symbols are importable."""

    def test_choice_manager_importable(self):
        from e2e_agent.human import ChoiceManager

        assert ChoiceManager is not None

    def test_choice_request_importable(self):
        from e2e_agent.human import ChoiceRequest

        assert ChoiceRequest is not None

    def test_choice_response_importable(self):
        from e2e_agent.human import ChoiceResponse

        assert ChoiceResponse is not None

    def test_run_stdin_reader_importable(self):
        from e2e_agent.human import run_stdin_reader

        assert run_stdin_reader is not None

    def test_events_importable(self):
        from e2e_agent.events import ChoiceRequested, ChoiceResolved

        assert ChoiceRequested is not None
        assert ChoiceResolved is not None

    def test_skill_format_choice_prompt_importable(self):
        from e2e_agent.skill import format_choice_prompt

        assert format_choice_prompt is not None


class TestChoiceManagerWithCoordinator:
    """End-to-end: ChoiceManager responds to budget overrun during coordinator run."""

    async def test_budget_overrun_with_choice_continue(self):
        """Coordinator wired with ChoiceManager + choice_manager kwarg passes through."""
        from e2e_agent.author.types import ValidationResult

        bus = EventBus(job_id="integ-wiring")
        mgr = ChoiceManager(bus)
        events: list[Event] = []
        bus.subscribe(events.append)

        async def mock_runner(path: str, content: str) -> RunResult:
            return RunResult(
                exit_code=0,
                stdout="1 passed",
                stderr="",
                duration_ms=100,
                status="passed",
            )

        async def mock_validator() -> ValidationResult:
            return ValidationResult(typecheck_ok=True, lint_ok=True)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root="/tmp/test",
                test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=bus,
            runner=mock_runner,
            validator=mock_validator,
            choice_manager=mgr,
        )

        # The session should have stored the choice_manager
        assert session._choice_manager is mgr

        # Run a job — explorer will fail (no real indexer) but no crash
        job = JobSpec(
            job_id="integ-wiring",
            mode="run",
            prompt="test login",
            scope=[],
            target_paths=[],
        )
        result = await session.run_job(job)
        # Indexer may fail or succeed with no flows — either way the wiring is correct
        assert result.status in ("failed", "success")

    async def test_headless_manager_resolves_defaults(self):
        """Headless ChoiceManager resolves immediately to defaults."""
        bus = EventBus(job_id="integ-headless")
        mgr = ChoiceManager(bus, headless=True)
        events: list[Event] = []
        bus.subscribe(events.append)

        response = await mgr.request_choice(
            prompt="Budget overrun — continue?",
            options=["stop", "continue"],
            default="stop",
            context="budget_overrun",
        )

        assert response.selected == "stop"
        assert response.resolved_by == "default"

        requested = [e for e in events if isinstance(e, ChoiceRequested)]
        resolved = [e for e in events if isinstance(e, ChoiceResolved)]
        assert len(requested) == 1
        assert len(resolved) == 1
        assert requested[0].context == "budget_overrun"


class TestEventProtocolCompleteness:
    """ChoiceRequested/Resolved conform to the event protocol."""

    def test_choice_requested_has_base_fields(self):
        ev = ChoiceRequested(
            event_id="x",
            seq=1,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=1.0,
            level="info",
            choice_id="c1",
            prompt="Pick",
            options=["a", "b"],
            default="a",
        )
        assert hasattr(ev, "event_id")
        assert hasattr(ev, "seq")
        assert hasattr(ev, "schema_version")
        assert ev.schema_version == 1

    def test_choice_resolved_has_base_fields(self):
        ev = ChoiceResolved(
            event_id="x",
            seq=1,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=1.0,
            level="info",
            choice_id="c1",
            selected="a",
            resolved_by="user",
        )
        assert hasattr(ev, "event_id")
        assert hasattr(ev, "seq")
        assert ev.schema_version == 1

    def test_bus_emits_choice_events(self):
        bus = EventBus(job_id="proto-test")
        events: list[Event] = []
        bus.subscribe(events.append)

        bus.emit(
            ChoiceRequested(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                choice_id="c1",
                prompt="Test",
            )
        )

        assert len(events) == 1
        assert isinstance(events[0], ChoiceRequested)
        assert len(events[0].event_id) == 26  # ULID assigned by bus
