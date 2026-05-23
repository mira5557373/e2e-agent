"""End-to-end integration tests for repair mode pipeline."""

from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import EventBus, FlowCompleted, RepairStarted
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex
from e2e_agent.types import BudgetConfig, JobSpec

BROKEN_SPEC = (
    "import { test, expect } from '@playwright/test';\n"
    "\n"
    "test.describe('Login', () => {\n"
    "  test('should complete login', async ({ page }) => {\n"
    "    await page.goto('/login');\n"
    "    await page.getByLabel(/email/i).fill('user@test.com');\n"
    "    await page.getByRole('button', { name: /submit/i }).click();\n"
    "    await expect(page).toHaveURL(/dashboard/);\n"
    "  });\n"
    "});\n"
)


def _make_config(tmp_path) -> CoordinatorConfig:
    return CoordinatorConfig(
        project_root=str(tmp_path),
        test_dir="tests",
        base_url="http://localhost:3000",
        budgets=BudgetConfig(iterations_per_flow=3, flake_runs=1),
        concurrency=1,
    )


async def _mock_indexer(root, store, bus):
    return ProjectIndex(
        framework=FrameworkFingerprint(name="generic", version=None, router=None),
        routes=[],
        components=[],
        endpoints=[],
    )


# --- Pipeline tests ---


async def test_repair_pipeline_green_on_first_run(tmp_path):
    """Spec that passes immediately should report green."""
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text(BROKEN_SPEC, encoding="utf-8")

    events = []
    bus = EventBus(job_id="repair-int-1")
    bus.subscribe(events.append)

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(
            exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed"
        )

    config = _make_config(tmp_path)
    session = CoordinatorSession(config, bus, indexer=_mock_indexer, runner=passing_runner)
    job = JobSpec(
        job_id="repair-int-1",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(spec)],
    )
    result = await session.run_job(job)
    assert result.status == "success"
    assert result.flows_completed == 1

    repair_events = [e for e in events if isinstance(e, RepairStarted)]
    assert len(repair_events) >= 1

    completed_events = [e for e in events if isinstance(e, FlowCompleted)]
    assert len(completed_events) == 1
    assert completed_events[0].status == "green"


async def test_repair_pipeline_fix_then_green(tmp_path):
    """Spec that fails then passes after fix should report green."""
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text(BROKEN_SPEC, encoding="utf-8")

    call_count = [0]

    async def fix_then_pass_runner(path: str, content: str) -> RunResult:
        call_count[0] += 1
        if call_count[0] <= 1:
            return RunResult(
                exit_code=1,
                stdout="",
                stderr="Error: locator resolved to 0 elements",
                duration_ms=2000,
                status="failed",
            )
        return RunResult(
            exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed"
        )

    bus = EventBus(job_id="repair-int-2")
    config = _make_config(tmp_path)
    session = CoordinatorSession(config, bus, indexer=_mock_indexer, runner=fix_then_pass_runner)
    job = JobSpec(
        job_id="repair-int-2",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(spec)],
    )
    result = await session.run_job(job)
    assert result.flows_completed == 1


async def test_repair_pipeline_multiple_targets(tmp_path):
    """Multiple repair targets should each get a flow."""
    d = tmp_path / "tests"
    d.mkdir()
    (d / "a.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")
    (d / "b.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(
            exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed"
        )

    bus = EventBus(job_id="repair-int-3")
    config = _make_config(tmp_path)
    session = CoordinatorSession(config, bus, indexer=_mock_indexer, runner=passing_runner)
    job = JobSpec(
        job_id="repair-int-3",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(d / "a.spec.ts"), str(d / "b.spec.ts")],
    )
    result = await session.run_job(job)
    assert result.flows_discovered == 2
    assert result.flows_completed == 2


async def test_repair_pipeline_nonexistent_target(tmp_path):
    """Non-existent target should result in no flows, not a crash."""
    bus = EventBus(job_id="repair-int-4")
    config = _make_config(tmp_path)
    session = CoordinatorSession(config, bus, indexer=_mock_indexer)
    job = JobSpec(
        job_id="repair-int-4",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(tmp_path / "nonexistent.spec.ts")],
    )
    result = await session.run_job(job)
    assert result.status == "success"
    assert result.flows_discovered == 0


async def test_repair_pipeline_event_ordering(tmp_path):
    """Events should be ordered: JobStarted -> RepairStarted -> FlowStarted -> ... -> JobCompleted."""
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text(BROKEN_SPEC, encoding="utf-8")

    events = []
    bus = EventBus(job_id="repair-int-5")
    bus.subscribe(events.append)

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(
            exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed"
        )

    config = _make_config(tmp_path)
    session = CoordinatorSession(config, bus, indexer=_mock_indexer, runner=passing_runner)
    job = JobSpec(
        job_id="repair-int-5",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(spec)],
    )
    await session.run_job(job)

    event_types = [type(e).__name__ for e in events]
    assert event_types[0] == "JobStarted"
    assert "RepairStarted" in event_types
    assert "FlowStarted" in event_types
    repair_idx = event_types.index("RepairStarted")
    flow_idx = event_types.index("FlowStarted")
    assert repair_idx < flow_idx

    seqs = [e.seq for e in events]
    assert seqs == sorted(seqs)


async def test_repair_pipeline_cancellation(tmp_path):
    """Cancelling during repair should stop processing remaining targets."""
    d = tmp_path / "tests"
    d.mkdir()
    (d / "a.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")
    (d / "b.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

    call_count = [0]

    async def slow_runner(path: str, content: str) -> RunResult:
        call_count[0] += 1
        return RunResult(
            exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed"
        )

    bus = EventBus(job_id="repair-int-6")
    config = _make_config(tmp_path)
    session = CoordinatorSession(config, bus, indexer=_mock_indexer, runner=slow_runner)
    session.cancel()
    job = JobSpec(
        job_id="repair-int-6",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(d / "a.spec.ts"), str(d / "b.spec.ts")],
    )
    result = await session.run_job(job)
    assert result.flows_cancelled >= 1
