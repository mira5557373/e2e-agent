"""Tests for CoordinatorSession.run_job orchestration."""

import asyncio

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig, JobResult
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    EventBus,
    FlowCancelled,
    FlowCompleted,
    FlowStarted,
    JobCompleted,
    JobFailed,
    JobStarted,
)
from e2e_agent.exceptions import IndexerError
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex, RouteInfo
from e2e_agent.types import BudgetConfig, JobSpec


def _make_job(mode: str = "run", prompt: str | None = None) -> JobSpec:
    return JobSpec(
        job_id="job-test-001",
        mode=mode,
        prompt=prompt,
        scope=[],
        target_paths=[],
    )


def _make_config(**overrides) -> CoordinatorConfig:
    defaults = dict(
        project_root="/app",
        test_dir="tests",
        base_url="http://localhost:3000",
    )
    defaults.update(overrides)
    return CoordinatorConfig(**defaults)


def _make_index(routes: list[RouteInfo] | None = None) -> ProjectIndex:
    if routes is None:
        routes = [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/login", file_path="app/login/page.tsx"),
        ]
    return ProjectIndex(
        framework=FrameworkFingerprint(name="nextjs", version="14.0.0", router="app"),
        routes=routes,
    )


async def _passing_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=1000, status="passed")


async def _passing_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


@pytest.fixture
def session_bus(redactor):
    return EventBus(job_id="session-test", redactor=redactor)


class TestRunJobRunMode:
    @pytest.mark.asyncio
    async def test_basic_run(self, session_bus, knowledge_store, tmp_project):
        index = _make_index()

        async def mock_indexer(root, store, bus):
            return index

        session = CoordinatorSession(
            config=_make_config(project_root=str(tmp_project)),
            bus=session_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_passing_runner,
            validator=_passing_validator,
        )
        result = await session.run_job(_make_job())
        assert isinstance(result, JobResult)
        assert result.job_id == "job-test-001"
        assert result.status == "success"
        assert result.flows_discovered >= 1
        assert result.flows_completed >= 1
        assert result.duration_ms > 0

    @pytest.mark.asyncio
    async def test_emits_job_started_and_completed(self, session_bus, knowledge_store, tmp_project):
        captured = []
        session_bus.subscribe(captured.append)

        async def mock_indexer(root, store, bus):
            return _make_index()

        session = CoordinatorSession(
            config=_make_config(project_root=str(tmp_project)),
            bus=session_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_passing_runner,
            validator=_passing_validator,
        )
        await session.run_job(_make_job())

        job_started = [e for e in captured if isinstance(e, JobStarted)]
        job_completed = [e for e in captured if isinstance(e, JobCompleted)]
        assert len(job_started) == 1
        assert job_started[0].mode == "run"
        assert len(job_completed) == 1

    @pytest.mark.asyncio
    async def test_emits_flow_events(self, session_bus, knowledge_store, tmp_project):
        captured = []
        session_bus.subscribe(captured.append)

        async def mock_indexer(root, store, bus):
            return _make_index()

        session = CoordinatorSession(
            config=_make_config(project_root=str(tmp_project)),
            bus=session_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_passing_runner,
            validator=_passing_validator,
        )
        await session.run_job(_make_job())

        flow_started = [e for e in captured if isinstance(e, FlowStarted)]
        flow_completed = [e for e in captured if isinstance(e, FlowCompleted)]
        assert len(flow_started) >= 1
        assert len(flow_completed) >= 1


class TestRunJobExploreMode:
    @pytest.mark.asyncio
    async def test_explore_only(self, session_bus, knowledge_store, tmp_project):
        async def mock_indexer(root, store, bus):
            return _make_index()

        session = CoordinatorSession(
            config=_make_config(project_root=str(tmp_project)),
            bus=session_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_passing_runner,
            validator=_passing_validator,
        )
        result = await session.run_job(_make_job(mode="explore"))
        assert result.status == "success"
        assert result.flows_discovered >= 1
        assert result.flows_completed == 0


class TestRunJobFailures:
    @pytest.mark.asyncio
    async def test_indexer_failure(self, session_bus, knowledge_store, tmp_project):
        async def failing_indexer(root, store, bus):
            raise IndexerError("indexer_unrecoverable: parse error")

        session = CoordinatorSession(
            config=_make_config(project_root=str(tmp_project)),
            bus=session_bus,
            store=knowledge_store,
            indexer=failing_indexer,
            runner=_passing_runner,
        )
        result = await session.run_job(_make_job())
        assert result.status == "failed"

    @pytest.mark.asyncio
    async def test_indexer_failure_emits_job_failed(
        self, session_bus, knowledge_store, tmp_project
    ):
        captured = []
        session_bus.subscribe(captured.append)

        async def failing_indexer(root, store, bus):
            raise IndexerError("parse error")

        session = CoordinatorSession(
            config=_make_config(project_root=str(tmp_project)),
            bus=session_bus,
            store=knowledge_store,
            indexer=failing_indexer,
            runner=_passing_runner,
        )
        await session.run_job(_make_job())
        job_failed = [e for e in captured if isinstance(e, JobFailed)]
        assert len(job_failed) == 1
        assert "parse error" in job_failed[0].error

    @pytest.mark.asyncio
    async def test_empty_flows(self, session_bus, knowledge_store, tmp_project):
        async def mock_indexer(root, store, bus):
            return _make_index(routes=[])

        session = CoordinatorSession(
            config=_make_config(project_root=str(tmp_project)),
            bus=session_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_passing_runner,
        )
        result = await session.run_job(_make_job())
        assert result.status == "success"
        assert result.flows_discovered == 0
        assert result.flows_completed == 0


class TestRunJobCancellation:
    @pytest.mark.asyncio
    async def test_cancel_before_dispatch(self, session_bus, knowledge_store, tmp_project):
        captured = []
        session_bus.subscribe(captured.append)

        async def mock_indexer(root, store, bus):
            return _make_index()

        session = CoordinatorSession(
            config=_make_config(project_root=str(tmp_project)),
            bus=session_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_passing_runner,
            validator=_passing_validator,
        )
        session.cancel()
        result = await session.run_job(_make_job())
        assert result.status in ("partial", "failed")
        cancelled = [e for e in captured if isinstance(e, FlowCancelled)]
        assert len(cancelled) >= 1

    @pytest.mark.asyncio
    async def test_budget_exhaustion_cancels(self, session_bus, knowledge_store, tmp_project):
        captured = []
        session_bus.subscribe(captured.append)

        async def mock_indexer(root, store, bus):
            return _make_index()

        cfg = _make_config(
            project_root=str(tmp_project),
            budgets=BudgetConfig(tokens_per_job=1),
        )
        session = CoordinatorSession(
            config=cfg,
            bus=session_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_passing_runner,
            validator=_passing_validator,
        )
        await session.run_job(_make_job())
        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(exhausted) >= 1

    @pytest.mark.asyncio
    async def test_soft_cap_warning_emitted(self, session_bus, knowledge_store, tmp_project):
        captured = []
        session_bus.subscribe(captured.append)

        async def mock_indexer(root, store, bus):
            return _make_index(routes=[RouteInfo(path="/", file_path="app/page.tsx")])

        cfg = _make_config(
            project_root=str(tmp_project),
            budgets=BudgetConfig(tokens_per_job=10),
            on_soft_overrun="stop",
        )
        session = CoordinatorSession(
            config=cfg,
            bus=session_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_passing_runner,
            validator=_passing_validator,
        )
        await session.run_job(_make_job())
        warnings = [e for e in captured if isinstance(e, BudgetWarning)]
        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(warnings) + len(exhausted) >= 1


class TestRunJobConcurrency:
    @pytest.mark.asyncio
    async def test_concurrency_greater_than_one(self, session_bus, knowledge_store, tmp_project):
        """Verify concurrency > 1 runs flows in parallel."""
        max_concurrent = 0
        current_concurrent = 0

        async def _tracking_runner(path: str, content: str) -> RunResult:
            nonlocal max_concurrent, current_concurrent
            current_concurrent += 1
            max_concurrent = max(max_concurrent, current_concurrent)
            await asyncio.sleep(0.05)
            current_concurrent -= 1
            return RunResult(
                exit_code=0, stdout="1 passed", stderr="", duration_ms=50, status="passed"
            )

        index = _make_index(
            routes=[
                RouteInfo(path="/", file_path="app/page.tsx"),
                RouteInfo(path="/login", file_path="app/login/page.tsx"),
                RouteInfo(path="/signup", file_path="app/signup/page.tsx"),
                RouteInfo(path="/dash", file_path="app/dash/page.tsx"),
            ]
        )

        async def mock_indexer(root, store, bus):
            return index

        session = CoordinatorSession(
            config=_make_config(project_root=str(tmp_project), concurrency=2),
            bus=session_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_tracking_runner,
            validator=_passing_validator,
        )
        result = await session.run_job(_make_job())
        assert result.status == "success"
        assert result.flows_completed >= 2
        assert max_concurrent == 2, f"Expected concurrency 2, saw {max_concurrent}"

    @pytest.mark.asyncio
    async def test_repair_mode_with_concurrency(
        self, session_bus, knowledge_store, tmp_project
    ):
        """Repair mode should also use parallel dispatch."""
        spec1 = tmp_project / "tests" / "login.spec.ts"
        spec2 = tmp_project / "tests" / "signup.spec.ts"
        spec1.write_text('test("login", async () => {})', encoding="utf-8")
        spec2.write_text('test("signup", async () => {})', encoding="utf-8")

        session = CoordinatorSession(
            config=_make_config(project_root=str(tmp_project), concurrency=2),
            bus=session_bus,
            store=knowledge_store,
            runner=_passing_runner,
            validator=_passing_validator,
        )
        job = _make_job(mode="repair")
        job.target_paths = [str(spec1), str(spec2)]
        result = await session.run_job(job)

        assert result.status in ("success", "partial")
        assert result.flows_discovered == 2
