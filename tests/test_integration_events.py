# tests/test_integration_events.py
"""Integration tests for event timeline ordering across all components."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    DraftCompleted,
    DraftStarted,
    Event,
    FlakeCheckCompleted,
    FlowCompleted,
    FlowDiscovered,
    FlowsPlanned,
    FlowStarted,
    IndexReady,
    JobCompleted,
    JobStarted,
    TestRunCompleted,
)
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


class TestEventSequenceOrdering:
    """Events from a full pipeline run have monotonically increasing seq numbers."""

    @pytest.mark.asyncio
    async def test_seq_monotonically_increases(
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
            JobSpec(job_id="int-seq-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert len(captured) > 0
        seqs = [e.seq for e in captured]
        for i in range(1, len(seqs)):
            assert seqs[i] > seqs[i - 1], (
                f"seq not monotonic at index {i}: {seqs[i - 1]} >= {seqs[i]}"
            )

    @pytest.mark.asyncio
    async def test_all_events_have_job_id_stamped(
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
            JobSpec(job_id="int-stamp-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            assert event.job_id == "integration-job-001", (
                f"{type(event).__name__} missing job_id stamp"
            )

    @pytest.mark.asyncio
    async def test_all_events_have_unique_event_ids(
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
            JobSpec(job_id="int-uid-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        ids = [e.event_id for e in captured]
        assert len(ids) == len(set(ids)), "Duplicate event_ids found"
        for eid in ids:
            assert len(eid) == 26, f"event_id should be 26-char ULID, got {len(eid)}: {eid}"


class TestEventTypeCompleteness:
    """A green pipeline run emits all expected event types in order."""

    @pytest.mark.asyncio
    async def test_green_run_emits_required_event_types(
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
            JobSpec(job_id="int-types-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        types_seen = {type(e) for e in captured}
        required_types = {
            JobStarted,
            IndexReady,
            FlowDiscovered,
            FlowsPlanned,
            FlowStarted,
            DraftStarted,
            DraftCompleted,
            TestRunCompleted,
            FlakeCheckCompleted,
            FlowCompleted,
            JobCompleted,
        }
        missing = required_types - types_seen
        assert not missing, f"Missing event types: {[t.__name__ for t in missing]}"

    @pytest.mark.asyncio
    async def test_job_started_is_first_event(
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
            JobSpec(job_id="int-first-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert isinstance(captured[0], JobStarted)

    @pytest.mark.asyncio
    async def test_job_completed_is_last_event(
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
            JobSpec(job_id="int-last-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert isinstance(captured[-1], JobCompleted)

    @pytest.mark.asyncio
    async def test_subagent_labels_present(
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
            JobSpec(job_id="int-sub-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        subagents_seen = {e.subagent for e in captured if e.subagent is not None}
        assert "coordinator" in subagents_seen
        assert "explorer" in subagents_seen
        assert "author" in subagents_seen
        assert "debugger" in subagents_seen


class TestEventOrderingUnderErrors:
    """Event ordering invariants hold even when the pipeline encounters errors."""

    @pytest.mark.asyncio
    async def test_seq_monotonic_with_failing_runner(
        self, integration_bus, integration_store, integration_project
    ):
        captured: list[Event] = []
        integration_bus.subscribe(captured.append)

        async def failing_runner(path: str, content: str) -> RunResult:
            return RunResult(
                exit_code=1, stdout="", stderr="Error: timeout", duration_ms=1000, status="failed"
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
            runner=failing_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="int-err-seq-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert len(captured) > 0
        seqs = [e.seq for e in captured]
        for i in range(1, len(seqs)):
            assert seqs[i] > seqs[i - 1], (
                f"seq not monotonic under errors at {i}: {seqs[i - 1]} >= {seqs[i]}"
            )
        assert isinstance(captured[0], JobStarted)
        assert isinstance(captured[-1], JobCompleted)
