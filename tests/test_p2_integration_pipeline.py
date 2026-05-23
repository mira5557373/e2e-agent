"""Cross-component integration tests for the P2 pipeline.

Exercises full CoordinatorSession with P2 features: dimensions (a11y + visual
regression), repair mode through parallel dispatch, and repair + dimensions together.
"""

from __future__ import annotations

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    A11yReport,
    Event,
    EventBus,
    RepairStarted,
    VisualRegression,
)
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex
from e2e_agent.types import BudgetConfig, JobSpec

BROKEN_SPEC = (
    "import { test, expect } from '@playwright/test';\n"
    "test('should login', async ({ page }) => {\n"
    "  await page.goto('/login');\n"
    "  await page.getByLabel(/email/i).fill('user@test.com');\n"
    "  await page.getByRole('button', { name: /submit/i }).click();\n"
    "  await expect(page).toHaveURL(/dashboard/);\n"
    "});\n"
)


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


async def _mock_indexer(root, store, bus):
    return ProjectIndex(
        framework=FrameworkFingerprint(name="generic"),
        routes=[],
        components=[],
        endpoints=[],
    )


# --- Dimensions through coordinator ---


class TestP2DimensionsPipeline:
    """Full pipeline with all 3 dimensions enabled flows through coordinator correctly."""

    async def test_dimensions_produce_audit_events(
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
                a11y=True,
                visual_regression=True,
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="p2-dim-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.status == "success"
        assert result.flows_completed >= 1

        a11y_events = [e for e in captured if isinstance(e, A11yReport)]
        vis_events = [e for e in captured if isinstance(e, VisualRegression)]
        assert len(a11y_events) >= 1, "A11yReport not emitted with a11y=True"
        assert len(vis_events) >= 1, "VisualRegression not emitted with visual_regression=True"

    async def test_no_audit_events_when_dimensions_disabled(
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
                a11y=False,
                visual_regression=False,
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="p2-dim-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        a11y_events = [e for e in captured if isinstance(e, A11yReport)]
        vis_events = [e for e in captured if isinstance(e, VisualRegression)]
        assert len(a11y_events) == 0
        assert len(vis_events) == 0

    async def test_audit_events_per_completed_flow(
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
                a11y=True,
                visual_regression=True,
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="p2-dim-003", mode="run", prompt=None, scope=[], target_paths=[])
        )

        a11y_events = [e for e in captured if isinstance(e, A11yReport)]
        assert len(a11y_events) == result.flows_completed


# --- Repair + parallel dispatch ---


class TestP2RepairWithParallel:
    """Repair mode through parallel dispatch with concurrency > 1."""

    async def test_repair_concurrent_multiple_targets(self, tmp_path):
        d = tmp_path / "tests"
        d.mkdir()
        for name in ("a.spec.ts", "b.spec.ts", "c.spec.ts"):
            (d / name).write_text(BROKEN_SPEC, encoding="utf-8")

        bus = EventBus(job_id="p2-rp-001")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_path),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(iterations_per_flow=3, flake_runs=1),
                concurrency=2,
            ),
            bus=bus,
            indexer=_mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(
                job_id="p2-rp-001",
                mode="repair",
                prompt=None,
                scope=[],
                target_paths=[str(d / n) for n in ("a.spec.ts", "b.spec.ts", "c.spec.ts")],
            )
        )

        assert result.flows_discovered == 3
        assert result.flows_completed == 3
        assert result.status == "success"

        repair_events = [e for e in captured if isinstance(e, RepairStarted)]
        assert len(repair_events) >= 1
        assert repair_events[0].target_count == 3

    async def test_repair_parallel_event_ordering(self, tmp_path):
        d = tmp_path / "tests"
        d.mkdir()
        (d / "x.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")
        (d / "y.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

        bus = EventBus(job_id="p2-rp-002")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_path),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(iterations_per_flow=3, flake_runs=1),
                concurrency=2,
            ),
            bus=bus,
            indexer=_mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(
                job_id="p2-rp-002",
                mode="repair",
                prompt=None,
                scope=[],
                target_paths=[str(d / "x.spec.ts"), str(d / "y.spec.ts")],
            )
        )

        seqs = [e.seq for e in captured]
        assert seqs == sorted(seqs), "Event seq not monotonic during parallel repair"


# --- Repair + dimensions ---


class TestP2RepairWithDimensions:
    """Repair mode with audit dimensions enabled."""

    async def test_repair_with_a11y_produces_audit_events(self, tmp_path):
        d = tmp_path / "tests"
        d.mkdir()
        (d / "login.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

        bus = EventBus(job_id="p2-rd-001")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_path),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(iterations_per_flow=3, flake_runs=1),
                a11y=True,
                visual_regression=True,
            ),
            bus=bus,
            indexer=_mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(
                job_id="p2-rd-001",
                mode="repair",
                prompt=None,
                scope=[],
                target_paths=[str(d / "login.spec.ts")],
            )
        )

        assert result.flows_completed == 1
        a11y = [e for e in captured if isinstance(e, A11yReport)]
        vis = [e for e in captured if isinstance(e, VisualRegression)]
        assert len(a11y) == 1, "A11yReport not emitted during repair with a11y=True"
        assert len(vis) == 1, "VisualRegression not emitted during repair with visual=True"

    async def test_repair_without_dimensions_no_audit(self, tmp_path):
        d = tmp_path / "tests"
        d.mkdir()
        (d / "login.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

        bus = EventBus(job_id="p2-rd-002")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_path),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(iterations_per_flow=3, flake_runs=1),
            ),
            bus=bus,
            indexer=_mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(
                job_id="p2-rd-002",
                mode="repair",
                prompt=None,
                scope=[],
                target_paths=[str(d / "login.spec.ts")],
            )
        )

        a11y = [e for e in captured if isinstance(e, A11yReport)]
        assert len(a11y) == 0


# --- Error propagation ---


class TestP2PipelineErrorPropagation:
    """P2 error paths: repair with bad targets, concurrent failures."""

    async def test_repair_nonexistent_target_no_crash(self, tmp_path):
        bus = EventBus(job_id="p2-err-001")
        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_path),
                test_dir="tests",
                base_url="http://localhost:3000",
                concurrency=2,
            ),
            bus=bus,
            indexer=_mock_indexer,
            runner=_green_runner,
        )
        result = await session.run_job(
            JobSpec(
                job_id="p2-err-001",
                mode="repair",
                prompt=None,
                scope=[],
                target_paths=[str(tmp_path / "nope.spec.ts")],
            )
        )
        assert result.status == "success"
        assert result.flows_discovered == 0

    async def test_all_red_repair_with_parallel(self, tmp_path):
        d = tmp_path / "tests"
        d.mkdir()
        (d / "a.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")
        (d / "b.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

        async def failing_runner(path: str, content: str) -> RunResult:
            return RunResult(
                exit_code=1,
                stdout="",
                stderr="Error: locator resolved to 0 elements",
                duration_ms=1000,
                status="failed",
            )

        bus = EventBus(job_id="p2-err-002")
        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_path),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(iterations_per_flow=2, flake_runs=1),
                concurrency=2,
            ),
            bus=bus,
            indexer=_mock_indexer,
            runner=failing_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(
                job_id="p2-err-002",
                mode="repair",
                prompt=None,
                scope=[],
                target_paths=[str(d / "a.spec.ts"), str(d / "b.spec.ts")],
            )
        )

        assert result.flows_discovered == 2
        for report in result.results:
            assert report.status == "red"
