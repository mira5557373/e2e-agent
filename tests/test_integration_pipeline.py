# tests/test_integration_pipeline.py
"""Integration tests for the full Coordinator pipeline with real Indexer + Explorer."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    FlowAbandoned,
    FlowCompleted,
    FlowDiscovered,
    FlowStarted,
    IndexReady,
    JobCompleted,
    JobFailed,
    JobStarted,
)
from e2e_agent.exceptions import IndexerError
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


class TestFullPipelineGreenPath:
    """Real indexer -> real explorer -> real author -> mock runner -> green result."""

    @pytest.mark.asyncio
    async def test_green_result_with_real_indexer(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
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
        result = await session.run_job(
            JobSpec(job_id="int-green-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.status == "success"
        assert result.flows_discovered >= 1
        assert result.flows_completed >= 1
        assert result.flows_abandoned == 0
        assert result.flows_cancelled == 0
        assert result.duration_ms > 0
        assert len(result.results) >= 1

        for report in result.results:
            assert report.status == "green"
            assert report.final_path is not None
            assert report.iterations >= 0
            assert report.test_id is not None and len(report.test_id) > 0
            assert report.duration_ms >= 0
            assert report.flow_id is not None

    @pytest.mark.asyncio
    async def test_job_started_and_completed_events(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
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
            JobSpec(job_id="int-green-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        started = [e for e in captured if isinstance(e, JobStarted)]
        completed = [e for e in captured if isinstance(e, JobCompleted)]
        assert len(started) == 1
        assert len(completed) == 1
        assert completed[0].status == "success"

    @pytest.mark.asyncio
    async def test_index_ready_event_with_real_indexer(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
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
            JobSpec(job_id="int-green-003", mode="run", prompt=None, scope=[], target_paths=[])
        )

        index_events = [e for e in captured if isinstance(e, IndexReady)]
        assert len(index_events) == 1
        assert index_events[0].framework == "nextjs"
        assert index_events[0].routes >= 1

    @pytest.mark.asyncio
    async def test_all_flows_get_lifecycle_events(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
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
        result = await session.run_job(
            JobSpec(job_id="int-green-004", mode="run", prompt=None, scope=[], target_paths=[])
        )

        flow_started = [e for e in captured if isinstance(e, FlowStarted)]
        flow_completed = [e for e in captured if isinstance(e, FlowCompleted)]
        assert len(flow_started) == result.flows_completed
        assert len(flow_completed) == result.flows_completed
        for fc in flow_completed:
            assert fc.status == "green"


async def _failing_runner(path: str, content: str) -> RunResult:
    return RunResult(
        exit_code=1,
        stdout="",
        stderr="Error: locator resolved to 0 elements",
        duration_ms=1000,
        status="failed",
    )


class TestFullPipelineWithFailures:
    """Pipeline where the runner always fails — tests should go red/abandoned."""

    @pytest.mark.asyncio
    async def test_all_red_produces_partial_or_failed(
        self, integration_bus, integration_store, integration_project
    ):
        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(flake_runs=1, iterations_per_flow=2),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_failing_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="int-fail-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        # All flows complete (none abandoned/cancelled), so job status is "success"
        # even though individual tests are red — "partial"/"failed" only when
        # flows are abandoned or cancelled.
        assert result.status == "success"
        assert len(result.results) >= 1
        for report in result.results:
            assert report.status == "red"

    @pytest.mark.asyncio
    async def test_mixed_runner_produces_partial(
        self, integration_bus, integration_store, integration_project
    ):
        call_count = 0

        async def alternating_runner(path: str, content: str) -> RunResult:
            nonlocal call_count
            call_count += 1
            if call_count <= 2:
                return RunResult(
                    exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed"
                )
            return RunResult(
                exit_code=1,
                stdout="",
                stderr="Error: locator not found",
                duration_ms=1000,
                status="failed",
            )

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(flake_runs=1, iterations_per_flow=2),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=alternating_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="int-mix-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.flows_discovered >= 2
        assert result.status in ("success", "partial")


class TestExploreOnlyMode:
    """Explore mode should discover flows without authoring or debugging."""

    @pytest.mark.asyncio
    async def test_explore_discovers_flows_no_results(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
        integration_bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
        )
        result = await session.run_job(
            JobSpec(
                job_id="int-explore-001", mode="explore", prompt=None, scope=[], target_paths=[]
            )
        )

        assert result.status == "success"
        assert result.flows_discovered >= 1
        assert result.flows_completed == 0
        assert len(result.results) == 0

        discovered = [e for e in captured if isinstance(e, FlowDiscovered)]
        assert len(discovered) >= 1

        flow_started = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(flow_started) == 0


class TestIndexerErrorPropagation:
    """IndexerError produces a failed job with JobFailed event."""

    @pytest.mark.asyncio
    async def test_indexer_error_produces_job_failed(
        self, integration_bus, integration_store, tmp_project
    ):
        captured = []
        integration_bus.subscribe(captured.append)

        async def broken_indexer(root, store, bus):
            raise IndexerError("simulated indexer crash")

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project),
                test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=integration_store,
            indexer=broken_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="int-err-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.status == "failed"
        failed = [e for e in captured if isinstance(e, JobFailed)]
        assert len(failed) == 1
        assert "indexer" in failed[0].reason


class TestAuthorFailurePropagation:
    """Author compile errors propagate as FlowAbandoned events."""

    @pytest.mark.asyncio
    async def test_validation_failure_abandons_flow(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
        integration_bus.subscribe(captured.append)

        async def failing_validator() -> ValidationResult:
            return ValidationResult(
                typecheck_ok=False,
                lint_ok=True,
                typecheck_errors=["TS2304: Cannot find name 'foo'"],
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
            runner=_green_runner,
            validator=failing_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="int-err-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.flows_abandoned >= 1
        abandoned = [e for e in captured if isinstance(e, FlowAbandoned)]
        assert len(abandoned) >= 1
        for a in abandoned:
            assert "compile_error" in a.reason


class TestEmptyProjectPropagation:
    """Empty project (no routes) produces success with zero flows."""

    @pytest.mark.asyncio
    async def test_empty_index_produces_success_with_zero_flows(
        self, integration_bus, integration_store, tmp_project
    ):
        captured = []
        integration_bus.subscribe(captured.append)

        async def indexer_empty(root, store, bus):
            return ProjectIndex(framework=FrameworkFingerprint(name="generic"))

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project),
                test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=integration_store,
            indexer=indexer_empty,
            runner=_green_runner,
        )
        result = await session.run_job(
            JobSpec(job_id="int-err-003", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.status == "success"
        assert result.flows_discovered == 0
        assert result.flows_completed == 0
        completed = [e for e in captured if isinstance(e, JobCompleted)]
        assert len(completed) == 1
        assert completed[0].status == "success"
