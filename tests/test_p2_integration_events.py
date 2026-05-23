"""P2 event timeline ordering and type completeness integration tests.

Verifies that pipeline runs with P2 features produce correct event sequences:
monotonic seq, unique IDs, all P2 event types present in appropriate modes.
"""

from __future__ import annotations

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    A11yReport,
    DraftCompleted,
    DraftStarted,
    Event,
    EventBus,
    FlakeCheckCompleted,
    FlowCompleted,
    FlowDiscovered,
    FlowsPlanned,
    FlowStarted,
    IndexReady,
    JobCompleted,
    JobStarted,
    RepairStarted,
    TestRunCompleted,
    VisualRegression,
)
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex
from e2e_agent.types import BudgetConfig, JobSpec

BROKEN_SPEC = (
    "import { test, expect } from '@playwright/test';\n"
    "test('login', async ({ page }) => {\n"
    "  await page.goto('/login');\n"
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


class TestP2EventTimelineOrdering:
    """Events from P2 pipeline runs maintain monotonic seq and unique IDs."""

    async def test_seq_monotonic_with_dimensions(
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
        await session.run_job(
            JobSpec(job_id="p2-seq-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert len(captured) > 0
        seqs = [e.seq for e in captured]
        for i in range(1, len(seqs)):
            assert seqs[i] > seqs[i - 1], f"seq not monotonic at {i}: {seqs[i - 1]} >= {seqs[i]}"

    async def test_all_events_have_unique_ulid_ids(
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
        await session.run_job(
            JobSpec(job_id="p2-uid-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        ids = [e.event_id for e in captured]
        assert len(ids) == len(set(ids)), "Duplicate event_ids found"
        for eid in ids:
            assert len(eid) == 26, f"event_id not a 26-char ULID: {eid!r}"

    async def test_all_events_stamped_with_job_id(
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
        await session.run_job(
            JobSpec(job_id="p2-stamp-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            assert event.job_id == "integration-job-001", (
                f"{type(event).__name__} has wrong job_id: {event.job_id}"
            )

    async def test_repair_seq_monotonic(self, tmp_path):
        d = tmp_path / "tests"
        d.mkdir()
        (d / "a.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

        bus = EventBus(job_id="p2-rseq-001")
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
                job_id="p2-rseq-001",
                mode="repair",
                prompt=None,
                scope=[],
                target_paths=[str(d / "a.spec.ts")],
            )
        )

        assert len(captured) > 0, "No events captured during repair run"
        seqs = [e.seq for e in captured]
        assert seqs == sorted(seqs)


class TestP2EventTypeCompleteness:
    """P2 pipeline runs emit all expected event types."""

    async def test_dimensions_run_emits_p1_and_p2_event_types(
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
        await session.run_job(
            JobSpec(job_id="p2-tc-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        types_seen = {type(e) for e in captured}
        p1_required = {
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
        p2_audit = {A11yReport, VisualRegression}

        missing_p1 = p1_required - types_seen
        assert not missing_p1, f"Missing P1 event types: {[t.__name__ for t in missing_p1]}"
        missing_p2 = p2_audit - types_seen
        assert not missing_p2, f"Missing P2 audit types: {[t.__name__ for t in missing_p2]}"

    async def test_repair_run_emits_repair_started(self, tmp_path):
        d = tmp_path / "tests"
        d.mkdir()
        (d / "login.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

        bus = EventBus(job_id="p2-tc-002")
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
                job_id="p2-tc-002",
                mode="repair",
                prompt=None,
                scope=[],
                target_paths=[str(d / "login.spec.ts")],
            )
        )

        types_seen = {type(e) for e in captured}
        assert RepairStarted in types_seen, "RepairStarted not emitted in repair mode"

    async def test_audit_events_appear_after_flow_started(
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
        await session.run_job(
            JobSpec(job_id="p2-tc-003", mode="run", prompt=None, scope=[], target_paths=[])
        )

        a11y_seqs = [e.seq for e in captured if isinstance(e, A11yReport)]
        flow_start_seqs = [e.seq for e in captured if isinstance(e, FlowStarted)]
        for aseq in a11y_seqs:
            assert any(aseq > fs for fs in flow_start_seqs), (
                "A11yReport appeared before any FlowStarted"
            )
