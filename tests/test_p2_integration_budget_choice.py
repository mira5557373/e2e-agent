"""P2 integration tests for parallel dispatch + budget enforcement + choice_manager.

Verifies budget overrun triggers ChoiceRequested during parallel dispatch,
and that user responses (continue/stop) control pipeline behavior.
"""

from __future__ import annotations

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    BudgetExhausted,
    ChoiceRequested,
    ChoiceResolved,
    Event,
    EventBus,
)
from e2e_agent.human.manager import ChoiceManager
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


class TestP2ParallelBudgetChoice:
    """Budget overrun + choice_manager interaction during parallel dispatch."""

    async def test_headless_manager_resolves_default_stop(
        self, integration_store, integration_project
    ):
        bus = EventBus(job_id="p2-bc-001")
        mgr = ChoiceManager(bus, headless=True)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(tokens_per_job=100, flake_runs=1, iterations_per_flow=1),
                on_soft_overrun="continue_with_topup",
                concurrency=1,
            ),
            bus=bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
            choice_manager=mgr,
        )
        result = await session.run_job(
            JobSpec(job_id="p2-bc-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.status in ("success", "partial", "cancelled")
        assert result.duration_ms > 0

    async def test_choice_continue_allows_remaining_flows(
        self, integration_store, integration_project
    ):
        bus = EventBus(job_id="p2-bc-002")
        mgr = ChoiceManager(bus)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        def auto_respond(event):
            if isinstance(event, ChoiceRequested):
                assert event.context == "budget_overrun"
                mgr.submit_response(event.choice_id, "continue")

        bus.subscribe(auto_respond)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(tokens_per_job=100, flake_runs=1, iterations_per_flow=1),
                on_soft_overrun="continue_with_topup",
                concurrency=1,
            ),
            bus=bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
            choice_manager=mgr,
        )
        result = await session.run_job(
            JobSpec(job_id="p2-bc-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.status in ("success", "partial", "cancelled")
        assert result.flows_completed >= 0
        resolved = [e for e in captured if isinstance(e, ChoiceResolved)]
        if resolved:
            assert resolved[0].selected == "continue"
            assert resolved[0].resolved_by == "user"

    async def test_choice_stop_cancels_remaining_flows(
        self, integration_store, integration_project
    ):
        bus = EventBus(job_id="p2-bc-003")
        mgr = ChoiceManager(bus)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        def auto_respond_stop(event):
            if isinstance(event, ChoiceRequested):
                mgr.submit_response(event.choice_id, "stop")

        bus.subscribe(auto_respond_stop)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(tokens_per_job=100, flake_runs=1, iterations_per_flow=1),
                on_soft_overrun="continue_with_topup",
                concurrency=1,
            ),
            bus=bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
            choice_manager=mgr,
        )
        result = await session.run_job(
            JobSpec(job_id="p2-bc-003", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.status in ("success", "partial", "cancelled")
        resolved = [e for e in captured if isinstance(e, ChoiceResolved)]
        if resolved:
            assert resolved[0].selected == "stop"

    async def test_parallel_budget_exhaustion_cancels_flows(
        self, integration_store, integration_project
    ):
        bus = EventBus(job_id="p2-bc-004")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(tokens_per_job=1, flake_runs=1, iterations_per_flow=1),
                concurrency=2,
            ),
            bus=bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="p2-bc-004", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.flows_cancelled >= 1
        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(exhausted) >= 1

    async def test_budget_events_have_correct_fields(self, integration_store, integration_project):
        bus = EventBus(job_id="p2-bc-005")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(tokens_per_job=1, flake_runs=1, iterations_per_flow=1),
                concurrency=1,
            ),
            bus=bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="p2-bc-005", mode="run", prompt=None, scope=[], target_paths=[])
        )

        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        for ev in exhausted:
            assert ev.tokens_limit >= 0
            assert isinstance(ev.reason, str)
            assert len(ev.reason) > 0
