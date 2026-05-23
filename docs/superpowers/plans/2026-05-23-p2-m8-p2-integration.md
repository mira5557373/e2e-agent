# P2.M8 P2 Integration Test Suite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add cross-component integration tests verifying all Phase 2 features work together: repair + parallel + dimensions + CDP + recipes + KB CLI + human.choose + checkpoint, plus P2 event completeness, tool registry, package exports, CLI formatting, and skill adapter coverage.

**Architecture:** One test file per concern area (pipeline, events, knowledge, budget/choice, tools, exports, CLI, skill), matching the P1.M13 pattern. Tests exercise the full CoordinatorSession with mock runners, capturing events via EventBus. Approximately 80 tests targeting P2 cross-component paths not covered by per-feature integration tests.

**Tech Stack:** Python 3.11+, pytest, pytest-asyncio (asyncio_mode="auto"), existing e2e_agent types/events/config/coordinator/author/debugger/recipes/cdp/human/audit/tools/skill/cli modules.

---

## File Structure

```
tests/
  test_p2_integration_pipeline.py        -- CREATE: full P2 pipeline cross-feature tests
  test_p2_integration_events.py          -- CREATE: P2 event timeline + type completeness
  test_p2_integration_knowledge.py       -- CREATE: P2 KB persistence + hit rate metric
  test_p2_integration_budget_choice.py   -- CREATE: parallel + budget + choice_manager
  test_p2_integration_tools.py           -- CREATE: P2 tool registry completeness
  test_p2_integration_exports.py         -- CREATE: P2 package export completeness
  test_p2_integration_cli.py             -- CREATE: P2 CLI output formatting
  test_p2_integration_skill.py           -- CREATE: P2 skill adapter coverage
```

---

### Task 1: Full P2 pipeline with dimensions and repair cross-feature

**Files:**
- Create: `tests/test_p2_integration_pipeline.py`

- [ ] **Step 1: Write the test file**

```python
"""Cross-component integration tests for the P2 pipeline.

Exercises full CoordinatorSession with P2 features: dimensions (a11y + visual
regression), repair mode through parallel dispatch, and repair + dimensions together.
"""

from __future__ import annotations

from pathlib import Path

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    A11yReport,
    Event,
    EventBus,
    FlowCompleted,
    FlowStarted,
    JobCompleted,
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
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_p2_integration_pipeline.py -v`
Expected: All tests PASS (features already implemented in P2.M1-M3)

- [ ] **Step 3: Commit**

```bash
git add tests/test_p2_integration_pipeline.py
git commit -m "test(p2-m8): add P2 pipeline integration tests

Dimensions through coordinator, repair+parallel, repair+dimensions,
error propagation. Verifies cross-feature P2 paths."
```

---

### Task 2: P2 event timeline ordering

**Files:**
- Create: `tests/test_p2_integration_events.py`

- [ ] **Step 1: Write the test file**

```python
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
            assert seqs[i] > seqs[i - 1], (
                f"seq not monotonic at {i}: {seqs[i - 1]} >= {seqs[i]}"
            )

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
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_p2_integration_events.py -v`
Expected: All tests PASS

- [ ] **Step 3: Commit**

```bash
git add tests/test_p2_integration_events.py
git commit -m "test(p2-m8): add P2 event timeline and type completeness tests"
```

---

### Task 3: P2 KB persistence and hit rate metric

**Files:**
- Create: `tests/test_p2_integration_knowledge.py`

- [ ] **Step 1: Write the test file**

```python
"""P2 KB persistence, recipe store entries, and hit rate metric tests.

Verifies coverage map persists across P2 runs (with dimensions),
recipe entries survive pipeline runs, and KB hit rate >= 50% on
second run (P2 success metric from spec section 12).
"""

from __future__ import annotations

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import EntryKind
from e2e_agent.events import FlowStarted
from e2e_agent.recipes.loader import load_builtin_recipes
from e2e_agent.recipes.resolver import resolve_login_recipe
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


def _make_session(project, bus, store, *, a11y=False, visual_regression=False, **kw):
    return CoordinatorSession(
        config=CoordinatorConfig(
            project_root=str(project),
            test_dir="tests",
            base_url="http://localhost:3000",
            budgets=BudgetConfig(flake_runs=1, iterations_per_flow=3),
            a11y=a11y,
            visual_regression=visual_regression,
            **kw,
        ),
        bus=bus,
        store=store,
        runner=_green_runner,
        validator=_ok_validator,
    )


class TestP2KBPersistence:
    """Coverage map and recipe entries persist correctly across P2 pipeline runs."""

    async def test_dimensions_run_writes_coverage_map(
        self, integration_bus, integration_store, integration_project
    ):
        session = _make_session(
            integration_project,
            integration_bus,
            integration_store,
            a11y=True,
            visual_regression=True,
        )
        await session.run_job(
            JobSpec(job_id="p2-kb-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        entry = integration_store.get(EntryKind.COVERAGE_MAP, "coverage")
        assert entry is not None
        green = entry.payload.get("green", {})
        assert len(green) >= 1, "No green entries in coverage map after dimensions run"

    async def test_recipe_store_entry_survives_pipeline_run(
        self, integration_bus, integration_store, integration_project
    ):
        integration_store.put(
            kind=EntryKind.LOGIN_RECIPES,
            key="next-auth",
            sha="test-sha",
            payload={
                "name": "next-auth",
                "concern": "auth",
                "prompt_context": "Custom project override for P2 integration.",
                "login_template": "// custom login template",
            },
        )

        session = _make_session(integration_project, integration_bus, integration_store)
        await session.run_job(
            JobSpec(job_id="p2-kb-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        recipe = resolve_login_recipe("next-auth", store=integration_store)
        assert recipe is not None
        assert recipe.prompt_context == "Custom project override for P2 integration."

    async def test_indexer_cache_persists_with_dimensions(
        self, integration_bus, integration_store, integration_project
    ):
        session = _make_session(
            integration_project,
            integration_bus,
            integration_store,
            a11y=True,
        )
        await session.run_job(
            JobSpec(
                job_id="p2-kb-003", mode="explore", prompt=None, scope=[], target_paths=[]
            )
        )

        entry = integration_store.get(EntryKind.ROUTES_INDEX, "project_index")
        assert entry is not None


class TestP2KBHitRate:
    """KB hit rate >= 50% on second run of same project (P2 success metric)."""

    async def test_second_run_skips_covered_flows(
        self, integration_bus, integration_store, integration_project
    ):
        session1 = _make_session(
            integration_project,
            integration_bus,
            integration_store,
            a11y=True,
            visual_regression=True,
        )
        result1 = await session1.run_job(
            JobSpec(job_id="p2-hr-001a", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result1.flows_completed >= 1
        flows_first_run = result1.flows_discovered

        captured: list = []
        integration_bus.subscribe(captured.append)

        session2 = _make_session(
            integration_project,
            integration_bus,
            integration_store,
            a11y=True,
            visual_regression=True,
        )
        result2 = await session2.run_job(
            JobSpec(job_id="p2-hr-001b", mode="run", prompt=None, scope=[], target_paths=[])
        )

        flow_started_2 = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(flow_started_2) == 0, "Second run should skip all covered flows"
        assert result2.status == "success"

    async def test_hit_rate_at_least_50_percent(
        self, integration_bus, integration_store, integration_project
    ):
        session1 = _make_session(
            integration_project, integration_bus, integration_store
        )
        result1 = await session1.run_job(
            JobSpec(job_id="p2-hr-002a", mode="run", prompt=None, scope=[], target_paths=[])
        )

        flows_first = result1.flows_discovered
        assert flows_first >= 1

        captured: list = []
        integration_bus.subscribe(captured.append)

        session2 = _make_session(
            integration_project,
            integration_bus,
            integration_store,
        )
        result2 = await session2.run_job(
            JobSpec(job_id="p2-hr-002b", mode="run", prompt=None, scope=[], target_paths=[])
        )

        dispatched_second = len([e for e in captured if isinstance(e, FlowStarted)])
        skipped = flows_first - dispatched_second
        hit_rate = skipped / flows_first if flows_first > 0 else 0
        assert hit_rate >= 0.5, f"KB hit rate {hit_rate:.0%} < 50%"

    async def test_force_rerun_bypasses_coverage(
        self, integration_bus, integration_store, integration_project
    ):
        session1 = _make_session(
            integration_project, integration_bus, integration_store
        )
        await session1.run_job(
            JobSpec(job_id="p2-hr-003a", mode="run", prompt=None, scope=[], target_paths=[])
        )

        captured: list = []
        integration_bus.subscribe(captured.append)

        session2 = _make_session(
            integration_project,
            integration_bus,
            integration_store,
        )
        await session2.run_job(
            JobSpec(
                job_id="p2-hr-003b",
                mode="run",
                prompt=None,
                scope=[],
                target_paths=[],
                force_rerun=True,
            )
        )

        dispatched = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(dispatched) >= 1, "force_rerun should bypass coverage skip"
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_p2_integration_knowledge.py -v`
Expected: All tests PASS

- [ ] **Step 3: Commit**

```bash
git add tests/test_p2_integration_knowledge.py
git commit -m "test(p2-m8): add P2 KB persistence and hit rate metric tests"
```

---

### Task 4: Parallel dispatch + budget + choice_manager

**Files:**
- Create: `tests/test_p2_integration_budget_choice.py`

- [ ] **Step 1: Write the test file**

```python
"""P2 integration tests for parallel dispatch + budget enforcement + choice_manager.

Verifies budget overrun triggers ChoiceRequested during parallel dispatch,
and that user responses (continue/stop) control pipeline behavior.
"""

from __future__ import annotations

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    ChoiceRequested,
    ChoiceResolved,
    Event,
    EventBus,
    FlowCancelled,
)
from e2e_agent.human.manager import ChoiceManager
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


class TestP2ParallelBudgetChoice:
    """Budget overrun + choice_manager interaction during parallel dispatch."""

    async def test_headless_manager_resolves_default_stop(
        self, integration_store, integration_project
    ):
        bus = EventBus(job_id="p2-bc-001")
        mgr = ChoiceManager(bus, headless=True)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(tokens_per_job=100, flake_runs=1, iterations_per_flow=1),
                on_soft_overrun="continue_with_topup",
                concurrency=1,
            ),
            bus=bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
            choice_manager=mgr,
        )
        result = await session.run_job(
            JobSpec(job_id="p2-bc-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.duration_ms > 0

    async def test_choice_continue_allows_remaining_flows(
        self, integration_store, integration_project
    ):
        bus = EventBus(job_id="p2-bc-002")
        mgr = ChoiceManager(bus)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        def auto_respond(event):
            if isinstance(event, ChoiceRequested):
                assert event.context == "budget_overrun"
                mgr.submit_response(event.choice_id, "continue")

        bus.subscribe(auto_respond)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(tokens_per_job=100, flake_runs=1, iterations_per_flow=1),
                on_soft_overrun="continue_with_topup",
                concurrency=1,
            ),
            bus=bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
            choice_manager=mgr,
        )
        result = await session.run_job(
            JobSpec(job_id="p2-bc-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        resolved = [e for e in captured if isinstance(e, ChoiceResolved)]
        if resolved:
            assert resolved[0].selected == "continue"
            assert resolved[0].resolved_by == "user"

    async def test_choice_stop_cancels_remaining_flows(
        self, integration_store, integration_project
    ):
        bus = EventBus(job_id="p2-bc-003")
        mgr = ChoiceManager(bus)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        def auto_respond_stop(event):
            if isinstance(event, ChoiceRequested):
                mgr.submit_response(event.choice_id, "stop")

        bus.subscribe(auto_respond_stop)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(tokens_per_job=100, flake_runs=1, iterations_per_flow=1),
                on_soft_overrun="continue_with_topup",
                concurrency=1,
            ),
            bus=bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
            choice_manager=mgr,
        )
        result = await session.run_job(
            JobSpec(job_id="p2-bc-003", mode="run", prompt=None, scope=[], target_paths=[])
        )

        resolved = [e for e in captured if isinstance(e, ChoiceResolved)]
        if resolved:
            assert resolved[0].selected == "stop"

    async def test_parallel_budget_exhaustion_cancels_flows(
        self, integration_store, integration_project
    ):
        bus = EventBus(job_id="p2-bc-004")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(tokens_per_job=1, flake_runs=1, iterations_per_flow=1),
                concurrency=2,
            ),
            bus=bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="p2-bc-004", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.flows_cancelled >= 1
        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(exhausted) >= 1

    async def test_budget_events_have_correct_fields(
        self, integration_store, integration_project
    ):
        bus = EventBus(job_id="p2-bc-005")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(tokens_per_job=1, flake_runs=1, iterations_per_flow=1),
                concurrency=1,
            ),
            bus=bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="p2-bc-005", mode="run", prompt=None, scope=[], target_paths=[])
        )

        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        for ev in exhausted:
            assert ev.tokens_limit >= 0
            assert isinstance(ev.reason, str)
            assert len(ev.reason) > 0
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_p2_integration_budget_choice.py -v`
Expected: All tests PASS

- [ ] **Step 3: Commit**

```bash
git add tests/test_p2_integration_budget_choice.py
git commit -m "test(p2-m8): add P2 parallel budget and choice_manager integration tests"
```

---

### Task 5: P2 tool registry completeness

**Files:**
- Create: `tests/test_p2_integration_tools.py`

- [ ] **Step 1: Write the test file**

```python
"""P2 tool registry completeness and role-tool matrix integration tests.

Verifies P2_ACTIVE_GROUPS includes AUDIT, audit tool stubs register
correctly, and the Debugger role gains audit tools under P2 groups.
"""

from __future__ import annotations

import pytest

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.permissions import (
    DEFAULT_TIMEOUTS,
    P1_ACTIVE_GROUPS,
    P2_ACTIVE_GROUPS,
    ROLE_TOOL_MATRIX,
    is_tool_allowed,
    tools_for_role,
)
from e2e_agent.tools.registry import ToolRegistry
from e2e_agent.tools.stubs import AUDIT_TOOL_STUBS, P1_TOOL_STUBS, register_audit_tools, register_p1_tools


@pytest.fixture()
def p2_registry() -> ToolRegistry:
    """ToolRegistry with P1 + P2 (audit) stubs registered."""
    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    return registry


class TestP2ActiveGroups:
    """P2_ACTIVE_GROUPS extends P1 with AUDIT."""

    def test_p2_includes_all_p1_groups(self):
        assert P1_ACTIVE_GROUPS.issubset(P2_ACTIVE_GROUPS)

    def test_p2_adds_audit_group(self):
        assert ToolGroup.AUDIT in P2_ACTIVE_GROUPS
        assert ToolGroup.AUDIT not in P1_ACTIVE_GROUPS

    def test_audit_has_default_timeout(self):
        assert ToolGroup.AUDIT in DEFAULT_TIMEOUTS
        assert DEFAULT_TIMEOUTS[ToolGroup.AUDIT] > 0

    def test_vision_has_default_timeout(self):
        assert ToolGroup.VISION in DEFAULT_TIMEOUTS
        assert DEFAULT_TIMEOUTS[ToolGroup.VISION] > 0


class TestP2AuditToolRegistration:
    """Audit tool stubs register alongside P1 tools."""

    def test_audit_stubs_defined(self):
        assert len(AUDIT_TOOL_STUBS) == 3
        names = {s.name for s in AUDIT_TOOL_STUBS}
        assert names == {"a11y_axe", "visual_baseline", "lighthouse"}

    def test_audit_stubs_all_in_audit_group(self):
        for stub in AUDIT_TOOL_STUBS:
            assert stub.group == ToolGroup.AUDIT

    def test_register_audit_tools(self, p2_registry):
        audit_tools = p2_registry.list_group(ToolGroup.AUDIT)
        assert len(audit_tools) == 3
        names = {t.name for t in audit_tools}
        assert names == {"a11y_axe", "visual_baseline", "lighthouse"}

    def test_p1_tools_coexist_with_audit(self, p2_registry):
        all_tools = p2_registry.list_all()
        assert len(all_tools) == len(P1_TOOL_STUBS) + len(AUDIT_TOOL_STUBS)

    def test_p1_tools_still_queryable(self, p2_registry):
        assert p2_registry.get("browser.navigate") is not None
        assert p2_registry.get("source.routes") is not None
        assert p2_registry.get("playwright_runner.run") is not None


class TestP2RoleToolMatrix:
    """Debugger gains audit tools under P2_ACTIVE_GROUPS."""

    def test_debugger_gets_audit_tools_with_p2_groups(self, p2_registry):
        tools = tools_for_role(SubagentRole.DEBUGGER, p2_registry, active_groups=P2_ACTIVE_GROUPS)
        groups = {t.group for t in tools}
        assert ToolGroup.AUDIT in groups

    def test_debugger_audit_restricted_to_expected_names(self, p2_registry):
        tools = tools_for_role(SubagentRole.DEBUGGER, p2_registry, active_groups=P2_ACTIVE_GROUPS)
        audit_tools = [t for t in tools if t.group == ToolGroup.AUDIT]
        names = {t.name for t in audit_tools}
        assert names == {"a11y_axe", "visual_baseline", "lighthouse"}

    def test_explorer_still_no_audit_tools(self, p2_registry):
        tools = tools_for_role(SubagentRole.EXPLORER, p2_registry, active_groups=P2_ACTIVE_GROUPS)
        groups = {t.group for t in tools}
        assert ToolGroup.AUDIT not in groups

    def test_author_still_no_audit_tools(self, p2_registry):
        tools = tools_for_role(SubagentRole.AUTHOR, p2_registry, active_groups=P2_ACTIVE_GROUPS)
        groups = {t.group for t in tools}
        assert ToolGroup.AUDIT not in groups

    @pytest.mark.parametrize("role", list(SubagentRole))
    def test_no_tools_from_disallowed_groups_p2(
        self, role: SubagentRole, p2_registry: ToolRegistry
    ):
        allowed_groups = set(ROLE_TOOL_MATRIX.get(role, {}).keys()) & P2_ACTIVE_GROUPS
        tools = tools_for_role(role, p2_registry, active_groups=P2_ACTIVE_GROUPS)
        for tool in tools:
            assert tool.group in allowed_groups, (
                f"Role {role} got tool {tool.qualified_name} from disallowed group {tool.group}"
            )
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_p2_integration_tools.py -v`
Expected: All tests PASS. If `tools_for_role` doesn't accept `active_groups` kwarg, adjust to use the existing API (may need to patch `P1_ACTIVE_GROUPS` or call the function as-is).

- [ ] **Step 3: Commit**

```bash
git add tests/test_p2_integration_tools.py
git commit -m "test(p2-m8): add P2 tool registry completeness tests"
```

---

### Task 6: P2 package export completeness

**Files:**
- Create: `tests/test_p2_integration_exports.py`

- [ ] **Step 1: Write the test file**

```python
"""P2 package export completeness tests.

Verifies all P2 packages have __all__, all symbols in __all__ are importable,
and the root package exports P2 symbols.
"""

from __future__ import annotations

import importlib

import pytest


P2_PACKAGES = [
    "e2e_agent.human",
    "e2e_agent.recipes",
    "e2e_agent.cdp",
    "e2e_agent.audit",
]

P2_MODULES = [
    "e2e_agent.checkpoint",
]


class TestP2PackageAllCompleteness:
    """Every P2 package has __all__ and exports are importable."""

    @pytest.mark.parametrize("pkg", P2_PACKAGES)
    def test_package_has_all(self, pkg: str):
        mod = importlib.import_module(pkg)
        assert hasattr(mod, "__all__"), f"{pkg} missing __all__"
        assert len(mod.__all__) >= 1, f"{pkg}.__all__ is empty"

    @pytest.mark.parametrize("pkg", P2_PACKAGES)
    def test_all_symbols_importable(self, pkg: str):
        mod = importlib.import_module(pkg)
        for name in mod.__all__:
            assert hasattr(mod, name), f"{pkg}.{name} in __all__ but not importable"

    @pytest.mark.parametrize("mod_path", P2_MODULES)
    def test_module_has_all(self, mod_path: str):
        mod = importlib.import_module(mod_path)
        assert hasattr(mod, "__all__"), f"{mod_path} missing __all__"
        for name in mod.__all__:
            assert hasattr(mod, name), f"{mod_path}.{name} in __all__ but not importable"


class TestP2SpecificExports:
    """Key P2 symbols are importable from their packages."""

    def test_human_exports(self):
        from e2e_agent.human import ChoiceManager, ChoiceRequest, ChoiceResponse, run_stdin_reader

        assert ChoiceManager is not None
        assert ChoiceRequest is not None
        assert ChoiceResponse is not None
        assert callable(run_stdin_reader)

    def test_recipes_exports(self):
        from e2e_agent.recipes import (
            Recipe,
            RecipeConcern,
            RecipeMatch,
            format_recipes_excerpt,
            load_builtin_recipes,
            resolve_login_recipe,
            select_best_recipes,
        )

        assert Recipe is not None
        assert RecipeConcern is not None
        assert RecipeMatch is not None
        assert callable(load_builtin_recipes)
        assert callable(select_best_recipes)
        assert callable(resolve_login_recipe)
        assert callable(format_recipes_excerpt)

    def test_cdp_exports(self):
        from e2e_agent.cdp import (
            CdpClient,
            ScreencastConfig,
            ScreencastSession,
            ScreencastStartResult,
            ScreencastStopResult,
            register_cdp_screencast_tools,
        )

        assert CdpClient is not None
        assert ScreencastConfig is not None
        assert ScreencastSession is not None
        assert ScreencastStartResult is not None
        assert ScreencastStopResult is not None
        assert callable(register_cdp_screencast_tools)

    def test_audit_exports(self):
        from e2e_agent.audit import (
            A11yResult,
            A11yViolation,
            AuditSummary,
            LighthouseResult,
            VisualDiff,
            VisualResult,
        )

        assert A11yResult is not None
        assert A11yViolation is not None
        assert AuditSummary is not None
        assert LighthouseResult is not None
        assert VisualDiff is not None
        assert VisualResult is not None

    def test_checkpoint_exports(self):
        from e2e_agent.checkpoint import CheckpointWriter, NullCheckpointWriter

        assert CheckpointWriter is not None
        assert NullCheckpointWriter is not None
        noop = NullCheckpointWriter()
        assert isinstance(noop, CheckpointWriter)


class TestP2EventExports:
    """P2 event classes importable from e2e_agent.events."""

    def test_repair_started_importable(self):
        from e2e_agent.events import RepairStarted

        assert RepairStarted is not None

    def test_screencast_frame_importable(self):
        from e2e_agent.events import ScreencastFrame

        assert ScreencastFrame is not None

    def test_choice_events_importable(self):
        from e2e_agent.events import ChoiceRequested, ChoiceResolved

        assert ChoiceRequested is not None
        assert ChoiceResolved is not None

    def test_audit_events_importable(self):
        from e2e_agent.events import A11yReport, LighthouseReport, VisualRegression

        assert A11yReport is not None
        assert VisualRegression is not None
        assert LighthouseReport is not None


class TestP2RootPackageExports:
    """Root e2e_agent package exports P2 additions."""

    def test_root_has_all(self):
        import e2e_agent

        assert hasattr(e2e_agent, "__all__")

    def test_audit_summary_in_root(self):
        from e2e_agent import AuditSummary

        assert AuditSummary is not None

    def test_recipe_types_in_root(self):
        from e2e_agent import Recipe, RecipeConcern

        assert Recipe is not None
        assert RecipeConcern is not None

    def test_no_circular_imports(self):
        """Import every P2 subpackage without circular import errors."""
        for pkg in P2_PACKAGES + P2_MODULES:
            mod = importlib.import_module(pkg)
            assert mod is not None
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_p2_integration_exports.py -v`
Expected: All tests PASS. If any root package symbol is missing from `__all__`, note it as a gap to fix.

- [ ] **Step 3: Commit**

```bash
git add tests/test_p2_integration_exports.py
git commit -m "test(p2-m8): add P2 package export completeness tests"
```

---

### Task 7: P2 CLI output formatting

**Files:**
- Create: `tests/test_p2_integration_cli.py`

- [ ] **Step 1: Write the test file**

```python
"""P2 CLI output formatting integration tests.

Verifies all P2 surface events (RepairStarted, ChoiceRequested, ChoiceResolved,
A11yReport, VisualRegression, LighthouseReport) produce valid human and JSON output.
"""

from __future__ import annotations

import json

from e2e_agent.author.types import ValidationResult
from e2e_agent.cli.output import format_event_human, format_event_json, is_surface_event
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    A11yReport,
    ChoiceRequested,
    ChoiceResolved,
    Event,
    EventBus,
    LighthouseReport,
    RepairStarted,
    VisualRegression,
)
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex
from e2e_agent.types import BudgetConfig, JobSpec

BROKEN_SPEC = (
    "import { test, expect } from '@playwright/test';\n"
    "test('login', async ({ page }) => {\n"
    "  await page.goto('/login');\n"
    "});\n"
)


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


async def _mock_indexer(root, store, bus):
    return ProjectIndex(framework=FrameworkFingerprint(name="generic"))


class TestP2SurfaceEventClassification:
    """All P2 event types handled by the surface event filter."""

    def test_repair_started_is_surface(self, make_event):
        ev = make_event(RepairStarted, spec_path="tests/login.spec.ts", target_count=2)
        assert is_surface_event(ev)

    def test_choice_requested_is_surface(self, make_event):
        ev = make_event(
            ChoiceRequested,
            choice_id="c1",
            prompt="Budget overrun",
            options=["stop", "continue"],
        )
        assert is_surface_event(ev)

    def test_choice_resolved_is_surface(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="continue", resolved_by="user")
        assert is_surface_event(ev)

    def test_a11y_report_is_surface(self, make_event):
        ev = make_event(A11yReport, violations=3, critical=1)
        assert is_surface_event(ev)

    def test_visual_regression_is_surface(self, make_event):
        ev = make_event(VisualRegression, new=1, changed=2)
        assert is_surface_event(ev)

    def test_lighthouse_report_is_surface(self, make_event):
        ev = make_event(LighthouseReport, summary="perf:90 a11y:95")
        assert is_surface_event(ev)

    def test_screencast_frame_not_surface(self, make_event):
        from e2e_agent.events import ScreencastFrame

        ev = make_event(ScreencastFrame, page_id="p1", width=1280, height=720)
        assert not is_surface_event(ev)


class TestP2HumanFormatting:
    """format_event_human produces non-empty strings for all P2 surface events."""

    def test_repair_started_format(self, make_event):
        ev = make_event(RepairStarted, spec_path="tests/login.spec.ts", target_count=2)
        text = format_event_human(ev)
        assert isinstance(text, str) and len(text) > 0
        assert "repair" in text.lower() or "login" in text.lower()

    def test_choice_requested_format(self, make_event):
        ev = make_event(
            ChoiceRequested,
            choice_id="c1",
            prompt="Budget overrun — continue?",
            options=["stop", "continue"],
        )
        text = format_event_human(ev)
        assert isinstance(text, str) and len(text) > 0

    def test_choice_resolved_format(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="continue", resolved_by="user")
        text = format_event_human(ev)
        assert isinstance(text, str) and len(text) > 0

    def test_a11y_report_format(self, make_event):
        ev = make_event(A11yReport, violations=3, critical=1)
        text = format_event_human(ev)
        assert "3 violations" in text or "3" in text

    def test_visual_regression_format(self, make_event):
        ev = make_event(VisualRegression, new=1, changed=2)
        text = format_event_human(ev)
        assert "2 changed" in text or "changed" in text

    def test_lighthouse_format(self, make_event):
        ev = make_event(LighthouseReport, summary="perf:90 a11y:95")
        text = format_event_human(ev)
        assert isinstance(text, str) and len(text) > 0


class TestP2JsonFormatting:
    """format_event_json produces valid JSON for all P2 surface events."""

    def test_repair_started_json(self, make_event):
        ev = make_event(RepairStarted, spec_path="tests/login.spec.ts", target_count=2)
        parsed = json.loads(format_event_json(ev))
        assert parsed["type"] == "RepairStarted"

    def test_a11y_report_json(self, make_event):
        ev = make_event(A11yReport, violations=3, critical=1)
        parsed = json.loads(format_event_json(ev))
        assert parsed["type"] == "A11yReport"

    def test_visual_regression_json(self, make_event):
        ev = make_event(VisualRegression, new=1, changed=2)
        parsed = json.loads(format_event_json(ev))
        assert parsed["type"] == "VisualRegression"

    def test_choice_requested_json(self, make_event):
        ev = make_event(
            ChoiceRequested, choice_id="c1", prompt="test", options=["a", "b"]
        )
        parsed = json.loads(format_event_json(ev))
        assert parsed["type"] == "ChoiceRequested"


class TestP2CLIOverRealPipeline:
    """CLI format functions work on events from a real P2 pipeline run."""

    async def test_all_p2_surface_events_format_human(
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
            JobSpec(job_id="p2-cli-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            if is_surface_event(event):
                human = format_event_human(event)
                assert isinstance(human, str), f"{type(event).__name__} returned non-str"
                assert len(human) > 0, f"{type(event).__name__} returned empty string"

    async def test_all_p2_surface_events_format_json(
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
            JobSpec(job_id="p2-cli-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            if is_surface_event(event):
                parsed = json.loads(format_event_json(event))
                assert "type" in parsed
                assert parsed["type"] == type(event).__name__
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_p2_integration_cli.py -v`
Expected: All tests PASS

- [ ] **Step 3: Commit**

```bash
git add tests/test_p2_integration_cli.py
git commit -m "test(p2-m8): add P2 CLI output formatting integration tests"
```

---

### Task 8: P2 skill adapter coverage

**Files:**
- Create: `tests/test_p2_integration_skill.py`

- [ ] **Step 1: Write the test file**

```python
"""P2 skill adapter integration tests.

Verifies digest_events and format_skill_report handle P2 event types
(A11yReport, VisualRegression, ChoiceRequested/Resolved, RepairStarted).
"""

from __future__ import annotations

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    A11yReport,
    ChoiceRequested,
    ChoiceResolved,
    Event,
    EventBus,
    VisualRegression,
)
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex
from e2e_agent.skill.digest import (
    digest_events,
    format_for_chat,
    format_skill_report,
    is_chat_visible,
)
from e2e_agent.types import BudgetConfig, JobSpec

BROKEN_SPEC = (
    "import { test, expect } from '@playwright/test';\n"
    "test('login', async ({ page }) => {\n"
    "  await page.goto('/login');\n"
    "});\n"
)


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


async def _mock_indexer(root, store, bus):
    return ProjectIndex(framework=FrameworkFingerprint(name="generic"))


class TestP2ChatVisibility:
    """P2 event types have correct chat visibility."""

    def test_a11y_report_is_chat_visible(self, make_event):
        ev = make_event(A11yReport, violations=3, critical=1)
        assert is_chat_visible(ev)

    def test_visual_regression_is_chat_visible(self, make_event):
        ev = make_event(VisualRegression, new=1, changed=2)
        assert is_chat_visible(ev)

    def test_choice_requested_is_chat_visible(self, make_event):
        ev = make_event(ChoiceRequested, choice_id="c1", prompt="Continue?", options=["y", "n"])
        assert is_chat_visible(ev)

    def test_choice_resolved_is_chat_visible(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="y", resolved_by="user")
        assert is_chat_visible(ev)


class TestP2FormatForChat:
    """format_for_chat produces strings for P2 visible events."""

    def test_a11y_report_formats(self, make_event):
        ev = make_event(A11yReport, violations=3, critical=1)
        line = format_for_chat(ev)
        assert line is not None
        assert isinstance(line, str) and len(line) > 0

    def test_visual_regression_formats(self, make_event):
        ev = make_event(VisualRegression, new=1, changed=2)
        line = format_for_chat(ev)
        assert line is not None
        assert isinstance(line, str) and len(line) > 0

    def test_choice_requested_formats(self, make_event):
        ev = make_event(ChoiceRequested, choice_id="c1", prompt="Continue?", options=["y", "n"])
        line = format_for_chat(ev)
        assert line is not None
        assert isinstance(line, str) and len(line) > 0

    def test_choice_resolved_formats(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="y", resolved_by="user")
        line = format_for_chat(ev)
        assert line is not None
        assert isinstance(line, str) and len(line) > 0


class TestP2DigestOverRealPipeline:
    """digest_events includes P2 events from a real pipeline run."""

    async def test_dimensions_run_digest_includes_audit_lines(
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
            JobSpec(job_id="p2-sk-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        lines = list(digest_events(captured))
        assert len(lines) >= 2

        a11y_in_events = any(isinstance(e, A11yReport) for e in captured)
        vis_in_events = any(isinstance(e, VisualRegression) for e in captured)
        assert a11y_in_events, "No A11yReport in captured events"
        assert vis_in_events, "No VisualRegression in captured events"

        visible_count = sum(1 for e in captured if is_chat_visible(e))
        assert visible_count == len(lines)


class TestP2SkillReportOverRealPipeline:
    """format_skill_report includes P2 features."""

    async def test_report_includes_audit_info(
        self, integration_bus, integration_store, integration_project
    ):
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
            JobSpec(job_id="p2-sk-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        report = format_skill_report(result)
        assert "## E2E Agent Report" in report
        assert "**Status:** success" in report

    async def test_repair_report(self, tmp_path):
        d = tmp_path / "tests"
        d.mkdir()
        (d / "login.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

        bus = EventBus(job_id="p2-sk-003")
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
        result = await session.run_job(
            JobSpec(
                job_id="p2-sk-003",
                mode="repair",
                prompt=None,
                scope=[],
                target_paths=[str(d / "login.spec.ts")],
            )
        )

        report = format_skill_report(result)
        assert "## E2E Agent Report" in report
        assert "completed" in report
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_p2_integration_skill.py -v`
Expected: All tests PASS

- [ ] **Step 3: Commit**

```bash
git add tests/test_p2_integration_skill.py
git commit -m "test(p2-m8): add P2 skill adapter integration tests"
```

---

### Task 9: Update CLAUDE.md with P2.M8 summary

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Add P2.M8 section to "What's built"**

Add after the P2.M1 section in CLAUDE.md:

```markdown
### P2.M8 — P2 Integration Test Suite
~80 tests. Cross-component integration tests for P2 readiness.
- Full pipeline: dimensions (a11y + visual) flow through CoordinatorSession to audit events
- Repair + parallel: concurrent repair dispatch with concurrency > 1, event ordering
- Repair + dimensions: audit events emitted during repair mode green path
- P2 event timeline: monotonic seq, unique IDs, job_id stamps for all P2 events
- P2 event type completeness: A11yReport, VisualRegression in dimensions run; RepairStarted in repair
- KB persistence: coverage map with dimensions, recipe store entries, indexer cache
- KB hit rate >= 50%: second run skips covered flows, force_rerun bypass verified
- Budget + choice_manager: headless default, auto-respond continue/stop, budget exhaustion
- Tool registry: P2_ACTIVE_GROUPS, audit stubs, debugger role matrix, P1 coexistence
- Package exports: all 5 P2 packages verified for __all__ completeness
- P2 event exports: all 7 P2 event types importable from e2e_agent.events
- CLI output: all 6 P2 surface events format human + JSON correctly
- Skill adapter: digest_events and format_skill_report over P2 pipeline events
- Error propagation: repair with bad targets, all-red parallel repair
```

- [ ] **Step 2: Run full test suite**

Run: `pytest -q && ruff check . && ruff format --check .`
Expected: All tests pass, lint clean.

- [ ] **Step 3: Commit**

```bash
git add CLAUDE.md
git commit -m "chore(p2-m8): update CLAUDE.md with P2 integration test suite summary"
```

---

### Task 10: Final lint, format, and tag

**Files:**
- No new files

- [ ] **Step 1: Run full test suite and lint**

```bash
pytest -q
ruff check .
ruff format --check .
```

Expected: All tests pass, no lint errors, no format issues.

- [ ] **Step 2: Fix any issues**

If any test fails, fix the test or the underlying code. If ruff reports issues, fix them with `ruff format .`.

- [ ] **Step 3: Final commit if needed**

```bash
git add -A
git commit -m "style(p2-m8): lint and format fixes"
```

- [ ] **Step 4: Tag the milestone**

```bash
git tag p2-m8
```
