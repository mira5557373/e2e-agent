"""Integration tests for the full Coordinator pipeline."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import EntryKind
from e2e_agent.events import (
    EventBus,
    FlowCompleted,
    FlowStarted,
    JobCompleted,
    JobStarted,
)
from e2e_agent.human.manager import ChoiceManager
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex, RouteInfo
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _failing_runner(path: str, content: str) -> RunResult:
    return RunResult(
        exit_code=1,
        stdout="",
        stderr="Error: locator resolved to 0 elements",
        duration_ms=1000,
        status="failed",
    )


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


def _small_index() -> ProjectIndex:
    return ProjectIndex(
        framework=FrameworkFingerprint(name="nextjs", version="14.0.0", router="app"),
        routes=[
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/login", file_path="app/login/page.tsx"),
        ],
    )


def _multi_route_index() -> ProjectIndex:
    return ProjectIndex(
        framework=FrameworkFingerprint(name="nextjs", version="14.0.0", router="app"),
        routes=[
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/login", file_path="app/login/page.tsx"),
            RouteInfo(path="/signup", file_path="app/signup/page.tsx"),
            RouteInfo(path="/dashboard", file_path="app/dashboard/page.tsx"),
        ],
    )


@pytest.fixture
def integration_bus(redactor):
    return EventBus(job_id="integration-test", redactor=redactor)


class TestFullPipelineGreen:
    @pytest.mark.asyncio
    async def test_all_flows_green(self, integration_bus, knowledge_store, tmp_project):
        captured = []
        integration_bus.subscribe(captured.append)

        async def mock_indexer(root, store, bus):
            return _small_index()

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project),
                test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(
                job_id="int-001",
                mode="run",
                prompt=None,
                scope=[],
                target_paths=[],
            )
        )

        assert result.status == "success"
        assert result.flows_completed >= 1
        assert result.flows_abandoned == 0
        assert result.flows_cancelled == 0
        assert result.duration_ms > 0

        started = [e for e in captured if isinstance(e, JobStarted)]
        completed = [e for e in captured if isinstance(e, JobCompleted)]
        assert len(started) == 1
        assert len(completed) == 1

    @pytest.mark.asyncio
    async def test_flow_lifecycle_events(self, integration_bus, knowledge_store, tmp_project):
        captured = []
        integration_bus.subscribe(captured.append)

        async def mock_indexer(root, store, bus):
            return _small_index()

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project),
                test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(
                job_id="int-002",
                mode="run",
                prompt=None,
                scope=[],
                target_paths=[],
            )
        )

        flow_started = [e for e in captured if isinstance(e, FlowStarted)]
        flow_completed = [e for e in captured if isinstance(e, FlowCompleted)]
        assert len(flow_started) >= 1
        assert len(flow_completed) >= 1
        for fc in flow_completed:
            assert fc.status == "green"


class TestFullPipelineWithFailures:
    @pytest.mark.asyncio
    async def test_debugger_fails_some_flows(self, integration_bus, knowledge_store, tmp_project):
        call_count = 0

        async def alternating_runner(path: str, content: str) -> RunResult:
            nonlocal call_count
            call_count += 1
            if call_count % 3 == 0:
                return RunResult(
                    exit_code=0, stdout="passed", stderr="", duration_ms=500, status="passed"
                )
            return RunResult(
                exit_code=1,
                stdout="",
                stderr="locator not found",
                duration_ms=1000,
                status="failed",
            )

        async def mock_indexer(root, store, bus):
            return _multi_route_index()

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(iterations_per_flow=3, flake_runs=1),
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=alternating_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(
                job_id="int-003",
                mode="run",
                prompt=None,
                scope=[],
                target_paths=[],
            )
        )

        assert result.flows_completed >= 1
        assert result.status in ("success", "partial")


class TestCoverageMapIntegration:
    @pytest.mark.asyncio
    async def test_green_flows_update_coverage(self, integration_bus, knowledge_store, tmp_project):
        async def mock_indexer(root, store, bus):
            return _small_index()

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project),
                test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(
                job_id="int-004",
                mode="run",
                prompt=None,
                scope=[],
                target_paths=[],
            )
        )

        entry = knowledge_store.get(EntryKind.COVERAGE_MAP, "coverage")
        assert entry is not None
        assert len(entry.payload.get("green", {})) >= 1

    @pytest.mark.asyncio
    async def test_second_run_skips_green(self, integration_bus, knowledge_store, tmp_project):
        captured = []

        async def mock_indexer(root, store, bus):
            return _small_index()

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project),
                test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )

        # First run populates coverage
        await session.run_job(
            JobSpec(
                job_id="int-005a",
                mode="run",
                prompt=None,
                scope=[],
                target_paths=[],
            )
        )

        # Second run -- subscribe to see what happens
        integration_bus.subscribe(captured.append)
        session2 = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project),
                test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result2 = await session2.run_job(
            JobSpec(
                job_id="int-005b",
                mode="run",
                prompt=None,
                scope=[],
                target_paths=[],
            )
        )

        assert result2.status == "success"
        flow_started_2 = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(flow_started_2) == 0


class TestExploreMode:
    @pytest.mark.asyncio
    async def test_explore_returns_discovered(self, integration_bus, knowledge_store, tmp_project):
        async def mock_indexer(root, store, bus):
            return _multi_route_index()

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project),
                test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
        )
        result = await session.run_job(
            JobSpec(
                job_id="int-006",
                mode="explore",
                prompt=None,
                scope=[],
                target_paths=[],
            )
        )
        assert result.status == "success"
        assert result.flows_discovered >= 1
        assert result.flows_completed == 0
        assert len(result.results) == 0


def test_package_exports():
    from e2e_agent.coordinator import (
        BudgetLedger,
        CoordinatorConfig,
        CoordinatorSession,
        JobResult,
        build_run_report,
        coverage_skip,
        flow_key,
        run_one_flow,
        update_coverage,
    )

    assert CoordinatorSession is not None
    assert BudgetLedger is not None
    assert CoordinatorConfig is not None
    assert JobResult is not None
    assert build_run_report is not None
    assert coverage_skip is not None
    assert flow_key is not None
    assert run_one_flow is not None
    assert update_coverage is not None


class TestCoordinatorChoiceManager:
    async def test_session_accepts_choice_manager(self, coordinator_config, bus):
        mgr = ChoiceManager(bus)
        session = CoordinatorSession(config=coordinator_config, bus=bus, choice_manager=mgr)
        assert session._choice_manager is mgr

    async def test_session_defaults_choice_manager_to_none(self, coordinator_config, bus):
        session = CoordinatorSession(config=coordinator_config, bus=bus)
        assert session._choice_manager is None
