"""Tests for Coordinator repair mode."""

from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import EventBus, RepairStarted
from e2e_agent.types import BudgetConfig, JobSpec


def _make_config(tmp_path) -> CoordinatorConfig:
    return CoordinatorConfig(
        project_root=str(tmp_path),
        test_dir="tests",
        base_url="http://localhost:3000",
        budgets=BudgetConfig(iterations_per_flow=3, flake_runs=1),
        concurrency=1,
    )


def _make_repair_job(target_paths: list[str]) -> JobSpec:
    return JobSpec(
        job_id="repair-job-1",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=target_paths,
    )


async def test_repair_mode_skips_explorer(tmp_path):
    """Repair mode should not call the Explorer or Indexer."""
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text("import { test } from '@playwright/test';", encoding="utf-8")

    indexer_called = [False]

    async def mock_indexer(root, store, bus):
        indexer_called[0] = True
        from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex

        return ProjectIndex(
            framework=FrameworkFingerprint(name="generic", version=None, router=None),
            routes=[],
            components=[],
            endpoints=[],
        )

    bus = EventBus(job_id="repair-job-1")
    config = _make_config(tmp_path)

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(
            exit_code=0, stdout="1 passed", stderr="", duration_ms=1000, status="passed"
        )

    session = CoordinatorSession(config, bus, indexer=mock_indexer, runner=passing_runner)
    job = _make_repair_job([str(spec)])
    result = await session.run_job(job)
    assert result.status in ("success", "partial")
    assert indexer_called[0] is False, "Indexer should not be called in repair mode"


async def test_repair_mode_emits_repair_started(tmp_path):
    """Repair mode should emit RepairStarted event."""
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text("content", encoding="utf-8")

    events = []

    async def mock_indexer(root, store, bus):
        from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex

        return ProjectIndex(
            framework=FrameworkFingerprint(name="generic", version=None, router=None),
            routes=[],
            components=[],
            endpoints=[],
        )

    bus = EventBus(job_id="repair-job-1")
    bus.subscribe(events.append)

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(
            exit_code=0, stdout="1 passed", stderr="", duration_ms=1000, status="passed"
        )

    config = _make_config(tmp_path)
    session = CoordinatorSession(config, bus, indexer=mock_indexer, runner=passing_runner)
    job = _make_repair_job([str(spec)])
    await session.run_job(job)
    repair_events = [e for e in events if isinstance(e, RepairStarted)]
    assert len(repair_events) >= 1
    assert repair_events[0].target_count == 1


async def test_repair_mode_empty_targets(tmp_path):
    """Repair mode with no valid targets should complete with success (no flows)."""

    async def mock_indexer(root, store, bus):
        from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex

        return ProjectIndex(
            framework=FrameworkFingerprint(name="generic", version=None, router=None),
            routes=[],
            components=[],
            endpoints=[],
        )

    bus = EventBus(job_id="repair-job-2")
    config = _make_config(tmp_path)
    session = CoordinatorSession(config, bus, indexer=mock_indexer)
    job = _make_repair_job([str(tmp_path / "nonexistent.spec.ts")])
    result = await session.run_job(job)
    assert result.status == "success"
    assert result.flows_discovered == 0


async def test_repair_mode_multiple_targets(tmp_path):
    """Repair mode with multiple targets creates a flow per target."""
    d = tmp_path / "tests"
    d.mkdir()
    (d / "a.spec.ts").write_text("a", encoding="utf-8")
    (d / "b.spec.ts").write_text("b", encoding="utf-8")

    async def mock_indexer(root, store, bus):
        from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex

        return ProjectIndex(
            framework=FrameworkFingerprint(name="generic", version=None, router=None),
            routes=[],
            components=[],
            endpoints=[],
        )

    bus = EventBus(job_id="repair-job-3")

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(
            exit_code=0, stdout="1 passed", stderr="", duration_ms=1000, status="passed"
        )

    config = _make_config(tmp_path)
    session = CoordinatorSession(config, bus, indexer=mock_indexer, runner=passing_runner)
    job = _make_repair_job([str(d / "a.spec.ts"), str(d / "b.spec.ts")])
    result = await session.run_job(job)
    assert result.flows_discovered == 2
