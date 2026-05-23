# tests/test_integration_cancellation.py
"""Integration tests for cancellation propagation through the pipeline."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import FlowCancelled, FlowCompleted
from e2e_agent.types import BudgetConfig, JobSpec


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


class TestCancelMidPipeline:
    """Calling cancel() mid-run cancels remaining flows."""

    @pytest.mark.asyncio
    async def test_cancel_after_first_flow(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
        integration_bus.subscribe(captured.append)
        flow_count = 0

        async def cancelling_runner(path: str, content: str) -> RunResult:
            nonlocal flow_count
            flow_count += 1
            return RunResult(
                exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed"
            )

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(flake_runs=1, iterations_per_flow=1),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=cancelling_runner,
            validator=_ok_validator,
        )

        def cancel_on_first_flow_complete(event):
            if isinstance(event, FlowCompleted):
                session.cancel()

        integration_bus.subscribe(cancel_on_first_flow_complete)

        result = await session.run_job(
            JobSpec(job_id="int-cancel-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        if result.flows_discovered > 1:
            assert result.flows_cancelled >= 1
            cancelled = [e for e in captured if isinstance(e, FlowCancelled)]
            assert len(cancelled) >= 1
            for c in cancelled:
                assert c.reason == "user_cancelled"

    @pytest.mark.asyncio
    async def test_cancel_before_run(self, integration_bus, integration_store, integration_project):
        captured = []
        integration_bus.subscribe(captured.append)

        async def noop_runner(path: str, content: str) -> RunResult:
            return RunResult(
                exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed"
            )

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(flake_runs=1, iterations_per_flow=1),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=noop_runner,
            validator=_ok_validator,
        )
        session.cancel()

        result = await session.run_job(
            JobSpec(job_id="int-cancel-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.flows_completed == 0
        if result.flows_discovered > 0:
            assert result.flows_cancelled == result.flows_discovered
