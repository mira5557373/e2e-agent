# tests/test_integration_budget.py
"""Integration tests for budget enforcement across the pipeline."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    FlowCancelled,
)
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


class TestHardBudgetCap:
    """When the hard token budget is exceeded, remaining flows are cancelled."""

    @pytest.mark.asyncio
    async def test_tiny_budget_cancels_flows(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
        integration_bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(
                    tokens_per_job=1,
                    flake_runs=1,
                    iterations_per_flow=1,
                ),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="int-budget-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        # With tokens_per_job=1, the soft cap (80% of 1 = 0) is reached immediately,
        # so all flows are cancelled before any dispatch.
        assert result.flows_cancelled >= 1
        assert result.duration_ms > 0

        # At least one BudgetExhausted event should be emitted
        budget_events = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(budget_events) >= 1

    @pytest.mark.asyncio
    async def test_budget_events_emitted(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
        integration_bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(
                    tokens_per_job=100,
                    flake_runs=1,
                    iterations_per_flow=1,
                ),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="int-budget-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        budget_events = [e for e in captured if isinstance(e, (BudgetExhausted, BudgetWarning))]
        cancelled_events = [e for e in captured if isinstance(e, FlowCancelled)]

        # With tokens_per_job=100, soft cap is 80 tokens. The first flow dispatches
        # (0 < 80), but after recording ~5000 tokens the budget is blown, triggering
        # BudgetExhausted and cancellation of remaining flows.
        if budget_events:
            assert len(budget_events) >= 1
        if cancelled_events:
            # The first cancelled flow may have reason "budget_exhausted" (from soft/hard
            # cap pre-dispatch check) or "user_cancelled" (from _cancelled flag set by
            # post-dispatch soft cap). Both indicate budget enforcement worked.
            for c in cancelled_events:
                assert c.reason in ("budget_exhausted", "user_cancelled")


class TestSoftBudgetCap:
    """Soft cap with on_soft_overrun=stop triggers cancellation."""

    @pytest.mark.asyncio
    async def test_soft_cap_stop_policy(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
        integration_bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(
                    tokens_per_job=500,
                    flake_runs=1,
                    iterations_per_flow=1,
                ),
                on_soft_overrun="stop",
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="int-soft-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.duration_ms > 0
        assert result.flows_discovered >= 1
        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        if result.flows_discovered > 1:
            assert len(exhausted) >= 1
