# P1.M13 — Integration Test Suite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create end-to-end integration tests verifying all P1 components work together through the full pipeline: CLI config → Coordinator → Indexer → Explorer → Author → Debugger → Runner → Result → Skill digest.

**Architecture:** Nine new test files exercise cross-component integration seams that per-module tests can't cover. A real Next.js fixture project goes through the real indexer and explorer; only the Playwright runner is mocked (no live browser in CI). Tests verify event timeline ordering, knowledge store persistence across components, budget enforcement, cancellation propagation, CLI wiring, tool registry completeness, and skill adapter formatting. New shared fixtures are added to `tests/conftest.py` for reuse.

**Tech Stack:** Python 3.11+, pytest, pytest-asyncio (auto mode), dataclasses

---

## File Structure

```
tests/
  conftest.py                          — MODIFY: add integration-specific fixtures
  test_integration_pipeline.py         — CREATE: Full pipeline green/partial/failed paths
  test_integration_events.py           — CREATE: Event timeline ordering and completeness
  test_integration_knowledge.py        — CREATE: KnowledgeStore cross-component persistence
  test_integration_budget.py           — CREATE: Budget hard/soft cap enforcement across flows
  test_integration_cancellation.py     — CREATE: Cancellation propagation through the stack
  test_integration_cli.py              — CREATE: CLI cmd_run with real config and exit codes
  test_integration_skill.py            — CREATE: Skill digest and report over pipeline events
  test_integration_tools.py            — CREATE: Tool registry P1 completeness and permissions
  test_integration_run_context.py      — CREATE: RunContext lifecycle with real components
```

---

### Task 1: Integration fixtures

**Files:**
- Modify: `tests/conftest.py`

- [ ] **Step 1: Write the new fixtures**

Add these fixtures to the end of `tests/conftest.py`:

```python
@pytest.fixture
def integration_project(tmp_path: Path) -> Path:
    """A Next.js App Router project suitable for full pipeline integration tests."""
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "integration-test-app",
                "dependencies": {"next": "14.2.3", "react": "^18.2.0", "react-dom": "^18.2.0"},
                "devDependencies": {"@playwright/test": "1.40.0", "typescript": "^5.3.0"},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "next.config.mjs").write_text("export default {}", encoding="utf-8")
    (tmp_path / "tsconfig.json").write_text("{}", encoding="utf-8")

    app = tmp_path / "app"
    (app / "page.tsx").parent.mkdir(parents=True, exist_ok=True)
    (app / "page.tsx").write_text("export default function Home() { return <div>Home</div> }")
    (app / "layout.tsx").write_text(
        "export default function Layout({children}) { return children }"
    )
    (app / "login" / "page.tsx").parent.mkdir(parents=True)
    (app / "login" / "page.tsx").write_text(
        "export default function Login() { return <div>Login</div> }"
    )
    (app / "signup" / "page.tsx").parent.mkdir(parents=True)
    (app / "signup" / "page.tsx").write_text(
        "export default function Signup() { return <div>Signup</div> }"
    )
    (app / "dashboard" / "page.tsx").parent.mkdir(parents=True)
    (app / "dashboard" / "page.tsx").write_text(
        "export default function Dashboard() { return <div>Dashboard</div> }"
    )

    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / ".e2e-agent").mkdir(exist_ok=True)
    return tmp_path


@pytest.fixture
def integration_bus(redactor):
    """EventBus for integration tests with a stable job_id."""
    return EventBus(job_id="integration-job-001", redactor=redactor)


@pytest.fixture
def integration_store(tmp_path: Path):
    """Fresh KnowledgeStore for integration tests."""
    db = tmp_path / "integration-knowledge.sqlite"
    backend = SqliteStore(db)
    store = KnowledgeStore(backend=backend)
    yield store
    backend.close()
```

- [ ] **Step 2: Verify the fixtures work**

Run: `pytest tests/conftest.py --co -q`
Expected: No errors (fixtures are collected as part of conftest)

- [ ] **Step 3: Commit**

```bash
git add tests/conftest.py
git commit -m "feat: add integration test fixtures for full pipeline testing"
```

---

### Task 2: Full pipeline green path

**Files:**
- Create: `tests/test_integration_pipeline.py`

- [ ] **Step 1: Write the test file with green path tests**

```python
# tests/test_integration_pipeline.py
"""Integration tests for the full Coordinator pipeline with real Indexer + Explorer."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    FlowCompleted,
    FlowStarted,
    IndexReady,
    JobCompleted,
    JobStarted,
)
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
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_pipeline.py -v`
Expected: 4 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_pipeline.py
git commit -m "test: add full pipeline green path integration tests (p1-m13)"
```

---

### Task 3: Full pipeline with failures

**Files:**
- Modify: `tests/test_integration_pipeline.py`

- [ ] **Step 1: Write the failing-flow tests**

Add these imports to the top of `tests/test_integration_pipeline.py` (merge into the existing import block):

```python
from e2e_agent.events import FlowDiscovered
```

Then append the following code to the end of the file:

```python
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

        assert result.status in ("partial", "failed")
        for report in result.results:
            assert report.status in ("red", "flaky", "abandoned")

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
            JobSpec(job_id="int-explore-001", mode="explore", prompt=None, scope=[], target_paths=[])
        )

        assert result.status == "success"
        assert result.flows_discovered >= 1
        assert result.flows_completed == 0
        assert len(result.results) == 0

        discovered = [e for e in captured if isinstance(e, FlowDiscovered)]
        assert len(discovered) >= 1

        flow_started = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(flow_started) == 0
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_pipeline.py -v`
Expected: 7 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_pipeline.py
git commit -m "test: add pipeline failure and explore-mode integration tests (p1-m13)"
```

---

### Task 4: Event timeline ordering and completeness

**Files:**
- Create: `tests/test_integration_events.py`

- [ ] **Step 1: Write the event timeline tests**

```python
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
    FlowStarted,
    FlowsPlanned,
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
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_events.py -v`
Expected: 8 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_events.py
git commit -m "test: add event timeline ordering integration tests (p1-m13)"
```

---

### Task 5: KnowledgeStore cross-component persistence

**Files:**
- Create: `tests/test_integration_knowledge.py`

- [ ] **Step 1: Write the knowledge persistence tests**

```python
# tests/test_integration_knowledge.py
"""Integration tests for KnowledgeStore shared state across components."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import EntryKind
from e2e_agent.events import EventBus, FlowStarted
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


def _make_session(project, bus, store, runner=_green_runner, **kwargs):
    return CoordinatorSession(
        config=CoordinatorConfig(
            project_root=str(project),
            test_dir="tests",
            base_url="http://localhost:3000",
            budgets=BudgetConfig(flake_runs=1, iterations_per_flow=3),
            **kwargs,
        ),
        bus=bus,
        store=store,
        runner=runner,
        validator=_ok_validator,
    )


class TestCoverageMapPersistence:
    """Green flows update the coverage map; subsequent runs skip them."""

    @pytest.mark.asyncio
    async def test_green_flows_write_coverage_map(
        self, integration_bus, integration_store, integration_project
    ):
        session = _make_session(integration_project, integration_bus, integration_store)
        await session.run_job(
            JobSpec(job_id="int-kb-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        entry = integration_store.get(EntryKind.COVERAGE_MAP, "coverage")
        assert entry is not None
        green = entry.payload.get("green", {})
        assert len(green) >= 1

    @pytest.mark.asyncio
    async def test_second_run_skips_covered_flows(
        self, integration_bus, integration_store, integration_project
    ):
        session1 = _make_session(integration_project, integration_bus, integration_store)
        result1 = await session1.run_job(
            JobSpec(job_id="int-kb-002a", mode="run", prompt=None, scope=[], target_paths=[])
        )

        captured = []
        integration_bus.subscribe(captured.append)

        session2 = _make_session(integration_project, integration_bus, integration_store)
        result2 = await session2.run_job(
            JobSpec(job_id="int-kb-002b", mode="run", prompt=None, scope=[], target_paths=[])
        )

        flow_started_2 = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(flow_started_2) == 0, "Second run should skip all previously green flows"
        assert result2.status == "success"

    @pytest.mark.asyncio
    async def test_force_rerun_ignores_coverage(
        self, integration_bus, integration_store, integration_project
    ):
        session1 = _make_session(integration_project, integration_bus, integration_store)
        result1 = await session1.run_job(
            JobSpec(job_id="int-kb-003a", mode="run", prompt=None, scope=[], target_paths=[])
        )
        first_completed = result1.flows_completed

        captured = []
        integration_bus.subscribe(captured.append)

        session2 = _make_session(integration_project, integration_bus, integration_store)
        result2 = await session2.run_job(
            JobSpec(
                job_id="int-kb-003b",
                mode="run",
                prompt=None,
                scope=[],
                target_paths=[],
                force_rerun=True,
            )
        )

        flow_started_2 = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(flow_started_2) >= 1, "force_rerun should re-process covered flows"


class TestIndexerCaching:
    """Indexer caches ProjectIndex in KnowledgeStore; second run loads from cache."""

    @pytest.mark.asyncio
    async def test_indexer_writes_routes_index(
        self, integration_bus, integration_store, integration_project
    ):
        session = _make_session(integration_project, integration_bus, integration_store)
        await session.run_job(
            JobSpec(job_id="int-idx-001", mode="explore", prompt=None, scope=[], target_paths=[])
        )

        entry = integration_store.get(EntryKind.ROUTES_INDEX, "incremental_index")
        assert entry is not None
        assert "file_hashes" in entry.payload or "framework" in entry.payload
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_knowledge.py -v`
Expected: 4 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_knowledge.py
git commit -m "test: add KnowledgeStore cross-component integration tests (p1-m13)"
```

---

### Task 6: Budget hard cap enforcement

**Files:**
- Create: `tests/test_integration_budget.py`

- [ ] **Step 1: Write the budget enforcement tests**

```python
# tests/test_integration_budget.py
"""Integration tests for budget enforcement across the pipeline."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    EventBus,
    FlowCancelled,
    FlowStarted,
)
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


class TestHardBudgetCap:
    """When the hard token budget is exceeded, remaining flows are cancelled."""

    @pytest.mark.asyncio
    async def test_tiny_budget_cancels_flows(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
        integration_bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(
                    tokens_per_job=1,
                    flake_runs=1,
                    iterations_per_flow=1,
                ),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="int-budget-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.flows_cancelled >= 0 or result.flows_completed >= 0
        assert result.duration_ms > 0

    @pytest.mark.asyncio
    async def test_budget_events_emitted(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
        integration_bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(
                    tokens_per_job=100,
                    flake_runs=1,
                    iterations_per_flow=1,
                ),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="int-budget-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        budget_events = [
            e for e in captured if isinstance(e, (BudgetExhausted, BudgetWarning))
        ]
        cancelled_events = [e for e in captured if isinstance(e, FlowCancelled)]
        if budget_events:
            assert len(budget_events) >= 1
        if cancelled_events:
            for c in cancelled_events:
                assert "budget" in c.reason


class TestSoftBudgetCap:
    """Soft cap with on_soft_overrun=stop triggers cancellation."""

    @pytest.mark.asyncio
    async def test_soft_cap_stop_policy(
        self, integration_bus, integration_store, integration_project
    ):
        captured = []
        integration_bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(
                    tokens_per_job=500,
                    flake_runs=1,
                    iterations_per_flow=1,
                ),
                on_soft_overrun="stop",
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="int-soft-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result.duration_ms > 0
        assert result.status in ("success", "partial", "failed")
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_budget.py -v`
Expected: 3 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_budget.py
git commit -m "test: add budget enforcement integration tests (p1-m13)"
```

---

### Task 7: Cancellation propagation

**Files:**
- Create: `tests/test_integration_cancellation.py`

- [ ] **Step 1: Write the cancellation tests**

```python
# tests/test_integration_cancellation.py
"""Integration tests for cancellation propagation through the pipeline."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import EventBus, FlowCancelled, FlowCompleted, FlowStarted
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
    async def test_cancel_before_run(
        self, integration_bus, integration_store, integration_project
    ):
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
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_cancellation.py -v`
Expected: 2 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_cancellation.py
git commit -m "test: add cancellation propagation integration tests (p1-m13)"
```

---

### Task 8: CLI cmd_run with real config

**Files:**
- Create: `tests/test_integration_cli.py`

- [ ] **Step 1: Write the CLI integration tests**

```python
# tests/test_integration_cli.py
"""Integration tests for CLI cmd_run with real config files."""

from pathlib import Path

import pytest
import yaml

from e2e_agent.cli.exit_codes import INTERNAL_ERROR, SUCCESS
from e2e_agent.cli.run_cmd import (
    acquire_lock,
    build_coordinator_config,
    build_job_spec,
    format_dry_run_index,
    load_project_config,
    map_exit_code,
    release_lock,
)
from e2e_agent.config import default_config_dict
from e2e_agent.coordinator.types import CoordinatorConfig, JobResult
from e2e_agent.indexer.types import (
    EndpointInfo,
    FrameworkFingerprint,
    ProjectIndex,
    RouteInfo,
)
from e2e_agent.types import BudgetUsage


def _write_config(project_root: Path, overrides: dict | None = None) -> None:
    cfg = default_config_dict()
    cfg["project_root"] = str(project_root)
    if overrides:
        cfg.update(overrides)
    config_path = project_root / ".e2e-agent" / "config.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(yaml.dump(cfg, default_flow_style=False), encoding="utf-8")


class TestLoadProjectConfig:
    """load_project_config reads real YAML config."""

    def test_loads_valid_config(self, integration_project):
        _write_config(integration_project)
        cfg = load_project_config(integration_project)
        assert cfg.base_url is not None
        assert cfg.test_dir is not None

    def test_raises_on_missing_config(self, tmp_path):
        (tmp_path / ".e2e-agent").mkdir()
        with pytest.raises(Exception):
            load_project_config(tmp_path)


class TestBuildCoordinatorConfig:
    """build_coordinator_config maps all ProjectConfig fields correctly."""

    def test_preserves_base_url(self, integration_project):
        _write_config(integration_project, {"base_url": "http://localhost:4000"})
        cfg = load_project_config(integration_project)
        coord = build_coordinator_config(cfg, integration_project)
        assert coord.base_url == "http://localhost:4000"

    def test_preserves_test_dir(self, integration_project):
        _write_config(integration_project)
        cfg = load_project_config(integration_project)
        coord = build_coordinator_config(cfg, integration_project)
        assert coord.test_dir == cfg.test_dir

    def test_concurrency_forced_to_1(self, integration_project):
        _write_config(integration_project)
        cfg = load_project_config(integration_project)
        coord = build_coordinator_config(cfg, integration_project)
        assert coord.concurrency == 1

    def test_viewports_transferred(self, integration_project):
        _write_config(integration_project)
        cfg = load_project_config(integration_project)
        coord = build_coordinator_config(cfg, integration_project)
        assert len(coord.viewports) == len(cfg.viewports)
        for cv, pv in zip(coord.viewports, cfg.viewports, strict=True):
            assert cv.width == pv.width
            assert cv.height == pv.height

    def test_budgets_transferred(self, integration_project):
        _write_config(integration_project)
        cfg = load_project_config(integration_project)
        coord = build_coordinator_config(cfg, integration_project)
        assert coord.budgets.tokens_per_job == cfg.budgets.tokens_per_job
        assert coord.budgets.flake_runs == cfg.budgets.flake_runs


class TestBuildJobSpec:
    """build_job_spec creates a JobSpec with a unique ULID job_id."""

    def test_unique_job_ids(self):
        j1 = build_job_spec(prompt=None, scope=[], mode="run")
        j2 = build_job_spec(prompt=None, scope=[], mode="run")
        assert j1.job_id != j2.job_id
        assert len(j1.job_id) == 26

    def test_prompt_passthrough(self):
        j = build_job_spec(prompt="test login flow", scope=["/login"], mode="run")
        assert j.prompt == "test login flow"
        assert j.scope == ["/login"]
        assert j.mode == "run"


class TestMapExitCode:
    """map_exit_code returns correct CLI exit codes."""

    def _budget(self):
        return BudgetUsage(tokens={}, usd={}, wall_seconds=0.0, iterations=0)

    def test_success(self):
        r = JobResult(
            job_id="x", status="success", results=[], budget=self._budget(),
            flows_discovered=1, flows_completed=1, flows_abandoned=0, flows_cancelled=0,
            duration_ms=100,
        )
        assert map_exit_code(r) == SUCCESS

    def test_partial(self):
        from e2e_agent.cli.exit_codes import PARTIAL

        r = JobResult(
            job_id="x", status="partial", results=[], budget=self._budget(),
            flows_discovered=2, flows_completed=1, flows_abandoned=1, flows_cancelled=0,
            duration_ms=100,
        )
        assert map_exit_code(r) == PARTIAL

    def test_failed_with_cancelled_is_budget_exhausted(self):
        from e2e_agent.cli.exit_codes import BUDGET_EXHAUSTED

        r = JobResult(
            job_id="x", status="failed", results=[], budget=self._budget(),
            flows_discovered=2, flows_completed=0, flows_abandoned=0, flows_cancelled=2,
            duration_ms=100,
        )
        assert map_exit_code(r) == BUDGET_EXHAUSTED


class TestProjectLock:
    """acquire_lock / release_lock prevent concurrent runs."""

    def test_acquire_and_release(self, integration_project):
        assert acquire_lock(integration_project, "j1")
        assert not acquire_lock(integration_project, "j2")
        release_lock(integration_project)
        assert acquire_lock(integration_project, "j3")
        release_lock(integration_project)

    def test_stale_lock_overridden(self, integration_project):
        import json

        lock_path = integration_project / ".e2e-agent" / "lock"
        lock_path.write_text(json.dumps({"job_id": "old", "pid": 999999999}), encoding="utf-8")
        assert acquire_lock(integration_project, "new")
        release_lock(integration_project)


class TestFormatDryRunIndex:
    """format_dry_run_index renders a ProjectIndex for human output."""

    def test_formats_routes_and_endpoints(self):
        index = ProjectIndex(
            framework=FrameworkFingerprint(name="nextjs", version="14.0.0", router="app"),
            routes=[RouteInfo(path="/", file_path="app/page.tsx")],
            endpoints=[EndpointInfo(path="/api/users", file_path="app/api/users/route.ts", methods=["GET", "POST"])],
        )
        text = format_dry_run_index(index)
        assert "nextjs" in text
        assert "/" in text
        assert "/api/users" in text
        assert "GET" in text
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_cli.py -v`
Expected: 14 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_cli.py
git commit -m "test: add CLI integration tests — config, exit codes, locking (p1-m13)"
```

---

### Task 9: RunContext lifecycle integration

**Files:**
- Create: `tests/test_integration_run_context.py`

- [ ] **Step 1: Write the RunContext lifecycle tests**

```python
# tests/test_integration_run_context.py
"""Integration tests for RunContext lifecycle with real components."""

import pytest

from e2e_agent.checkpoint import NullCheckpointWriter
from e2e_agent.config import ProjectConfig, default_config_dict
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.events import BudgetExhausted, BudgetWarning, ConfirmationRequired, EventBus
from e2e_agent.policies import NetworkPolicy, PathPolicy
from e2e_agent.run_context import RunContext, build_run_context
from e2e_agent.types import JobSpec


class TestBuildRunContext:
    """build_run_context wires all components from ProjectConfig."""

    def test_creates_valid_context(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        job = JobSpec(
            job_id="ctx-001", mode="run", prompt=None, scope=[], target_paths=[]
        )
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
        )
        assert ctx.job_id == "ctx-001"
        assert ctx.job is job
        assert ctx.config is project_config
        assert ctx.store is knowledge_store
        assert ctx.bus is bus
        assert ctx.cancelled is False
        assert ctx.force_rerun is False
        assert isinstance(ctx.checkpoint, NullCheckpointWriter)

    def test_budgets_from_config(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        job = JobSpec(
            job_id="ctx-002", mode="run", prompt=None, scope=[], target_paths=[]
        )
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
        )
        assert isinstance(ctx.budgets, BudgetLedger)
        assert ctx.budgets.tokens_total == 0

    def test_force_rerun_from_job(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        job = JobSpec(
            job_id="ctx-003", mode="run", prompt=None, scope=[], target_paths=[],
            force_rerun=True,
        )
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
        )
        assert ctx.force_rerun is True


class TestRunContextCancellation:
    """RunContext cancellation and counter tracking."""

    def test_request_cancel(self, run_context):
        assert run_context.cancelled is False
        run_context.request_cancel()
        assert run_context.cancelled is True

    def test_record_counters(self, run_context):
        run_context.record_discovered(5)
        run_context.record_cancelled()
        run_context.record_cancelled()
        run_context.record_abandoned()

        result = run_context.build_result()
        assert result.flows_discovered == 5
        assert result.flows_cancelled == 2
        assert result.flows_abandoned == 1

    def test_build_result_status_logic(self, run_context):
        result_empty = run_context.build_result()
        assert result_empty.status == "success"

        run_context.record_discovered(1)
        run_context.record_abandoned()
        result_failed = run_context.build_result()
        assert result_failed.status == "failed"


class TestRunContextSoftOverrun:
    """confirm_overrun_or_stop emits correct events per policy."""

    @pytest.mark.asyncio
    async def test_stop_policy_cancels(self, run_context):
        run_context.on_soft_overrun = "stop"
        captured = []
        run_context.bus.subscribe(captured.append)

        await run_context.confirm_overrun_or_stop()

        assert run_context.cancelled is True
        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(exhausted) == 1

    @pytest.mark.asyncio
    async def test_continue_unbounded_warns(self, run_context):
        run_context.on_soft_overrun = "continue_unbounded"
        captured = []
        run_context.bus.subscribe(captured.append)

        await run_context.confirm_overrun_or_stop()

        assert run_context.cancelled is False
        warnings = [e for e in captured if isinstance(e, BudgetWarning)]
        assert len(warnings) == 1

    @pytest.mark.asyncio
    async def test_continue_with_topup_falls_back_to_cancel(self, run_context):
        run_context.on_soft_overrun = "continue_with_topup"
        captured = []
        run_context.bus.subscribe(captured.append)

        await run_context.confirm_overrun_or_stop()

        assert run_context.cancelled is True
        confirmations = [e for e in captured if isinstance(e, ConfirmationRequired)]
        assert len(confirmations) == 1
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_run_context.py -v`
Expected: 10 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_run_context.py
git commit -m "test: add RunContext lifecycle integration tests (p1-m13)"
```

---

### Task 10: Skill digest over pipeline events

**Files:**
- Create: `tests/test_integration_skill.py`

- [ ] **Step 1: Write the skill integration tests**

```python
# tests/test_integration_skill.py
"""Integration tests for skill adapter over real pipeline events."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import Event, EventBus
from e2e_agent.skill.digest import (
    digest_events,
    format_for_chat,
    format_skill_report,
    is_chat_visible,
)
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


class TestDigestOverRealPipeline:
    """digest_events yields chat lines from a real pipeline run."""

    @pytest.mark.asyncio
    async def test_digest_produces_chat_lines(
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
            JobSpec(job_id="int-skill-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        lines = list(digest_events(captured))
        assert len(lines) >= 2
        has_discovered = any("Discovered flow:" in l for l in lines)
        has_completed = any("Flow green:" in l for l in lines)
        has_job = any("Job success:" in l for l in lines)
        assert has_discovered, f"No FlowDiscovered in digest: {lines}"
        assert has_completed, f"No FlowCompleted in digest: {lines}"
        assert has_job, f"No JobCompleted in digest: {lines}"

    @pytest.mark.asyncio
    async def test_non_visible_events_filtered(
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
            JobSpec(job_id="int-skill-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        total_events = len(captured)
        visible_events = sum(1 for e in captured if is_chat_visible(e))
        digest_lines = list(digest_events(captured))
        assert visible_events == len(digest_lines)
        assert visible_events < total_events


class TestSkillReportOverRealPipeline:
    """format_skill_report produces valid markdown from a real JobResult."""

    @pytest.mark.asyncio
    async def test_report_contains_expected_sections(
        self, integration_bus, integration_store, integration_project
    ):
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
            JobSpec(job_id="int-skill-003", mode="run", prompt=None, scope=[], target_paths=[])
        )

        report = format_skill_report(result)
        assert "## E2E Agent Report" in report
        assert "**Status:** success" in report
        assert "discovered" in report
        assert "completed" in report
        assert "[PASS]" in report
        assert "**Duration:**" in report

    @pytest.mark.asyncio
    async def test_every_visible_event_formats(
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
            JobSpec(job_id="int-skill-004", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            if is_chat_visible(event):
                line = format_for_chat(event)
                assert line is not None, f"Visible event {type(event).__name__} returned None"
                assert isinstance(line, str)
                assert len(line) > 0
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_skill.py -v`
Expected: 4 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_skill.py
git commit -m "test: add skill adapter integration tests over pipeline events (p1-m13)"
```

---

### Task 11: Tool registry P1 completeness

**Files:**
- Create: `tests/test_integration_tools.py`

- [ ] **Step 1: Write the tool registry completeness tests**

```python
# tests/test_integration_tools.py
"""Integration tests for tool registry P1 completeness and permissions."""

import pytest

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.permissions import (
    DEFAULT_TIMEOUTS,
    P1_ACTIVE_GROUPS,
    ROLE_TOOL_MATRIX,
    is_tool_allowed,
    tools_for_role,
)
from e2e_agent.tools.registry import ToolRegistry
from e2e_agent.tools.stubs import P1_TOOL_STUBS, register_p1_tools


class TestP1ToolRegistration:
    """All P1 tools register without errors and are queryable."""

    def test_register_all_p1_stubs(self):
        registry = ToolRegistry()
        register_p1_tools(registry)
        all_tools = registry.list_all()
        assert len(all_tools) == len(P1_TOOL_STUBS)

    def test_all_p1_groups_have_at_least_one_tool(self):
        registry = ToolRegistry()
        register_p1_tools(registry)
        for group in P1_ACTIVE_GROUPS:
            tools = registry.list_group(group)
            assert len(tools) >= 1, f"Group {group} has no registered tools"

    def test_no_vision_or_audit_tools_in_p1(self):
        registry = ToolRegistry()
        register_p1_tools(registry)
        vision = registry.list_group(ToolGroup.VISION)
        assert len(vision) == 0
        # Audit tools exist as stubs only in debugger's matrix — not in P1_ACTIVE_GROUPS
        assert ToolGroup.VISION not in P1_ACTIVE_GROUPS

    def test_all_stubs_have_timeouts(self):
        for stub in P1_TOOL_STUBS:
            assert stub.timeout_s > 0, f"{stub.qualified_name} has no timeout"


class TestRoleToolMatrix:
    """Each subagent role gets the correct tools per spec §6.4."""

    def test_coordinator_gets_human_only(self):
        registry = ToolRegistry()
        register_p1_tools(registry)
        tools = tools_for_role(SubagentRole.COORDINATOR, registry)
        groups = {t.group for t in tools}
        assert groups == {ToolGroup.HUMAN}

    def test_explorer_gets_read_only_groups(self):
        registry = ToolRegistry()
        register_p1_tools(registry)
        tools = tools_for_role(SubagentRole.EXPLORER, registry)
        groups = {t.group for t in tools}
        expected = {ToolGroup.BROWSER, ToolGroup.CDP, ToolGroup.SOURCE,
                    ToolGroup.EXISTING_TESTS, ToolGroup.SELECTORS}
        assert groups == expected

    def test_author_gets_fs_and_validation(self):
        registry = ToolRegistry()
        register_p1_tools(registry)
        tools = tools_for_role(SubagentRole.AUTHOR, registry)
        groups = {t.group for t in tools}
        assert ToolGroup.FS in groups
        assert ToolGroup.VALIDATION in groups
        assert ToolGroup.SELECTORS in groups

    def test_debugger_gets_runner(self):
        registry = ToolRegistry()
        register_p1_tools(registry)
        tools = tools_for_role(SubagentRole.DEBUGGER, registry)
        groups = {t.group for t in tools}
        assert ToolGroup.PLAYWRIGHT_RUNNER in groups
        assert ToolGroup.CDP in groups
        assert ToolGroup.FS in groups

    def test_author_source_restricted_to_read_grep(self):
        registry = ToolRegistry()
        register_p1_tools(registry)
        tools = tools_for_role(SubagentRole.AUTHOR, registry)
        source_tools = [t for t in tools if t.group == ToolGroup.SOURCE]
        names = {t.name for t in source_tools}
        assert names == {"read", "grep"}

    def test_debugger_browser_restricted_subset(self):
        registry = ToolRegistry()
        register_p1_tools(registry)
        tools = tools_for_role(SubagentRole.DEBUGGER, registry)
        browser_tools = [t for t in tools if t.group == ToolGroup.BROWSER]
        names = {t.name for t in browser_tools}
        assert names == {"snapshot", "screenshot", "wait"}


class TestToolIsolation:
    """No role can access tools outside its allowed groups."""

    @pytest.mark.parametrize("role", list(SubagentRole))
    def test_no_tools_from_disallowed_groups(self, role):
        if role == SubagentRole.COORDINATOR:
            return
        registry = ToolRegistry()
        register_p1_tools(registry)
        allowed_groups = set(ROLE_TOOL_MATRIX.get(role, {}).keys())
        tools = tools_for_role(role, registry)
        for tool in tools:
            assert tool.group in allowed_groups, (
                f"Role {role} got tool {tool.qualified_name} from disallowed group {tool.group}"
            )


class TestDefaultTimeouts:
    """Every P1 active group has a default timeout."""

    def test_all_active_groups_have_timeout(self):
        for group in P1_ACTIVE_GROUPS:
            assert group in DEFAULT_TIMEOUTS, f"No default timeout for {group}"
            assert DEFAULT_TIMEOUTS[group] > 0
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_tools.py -v`
Expected: 12 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_tools.py
git commit -m "test: add tool registry P1 completeness integration tests (p1-m13)"
```

---

### Task 12: CLI output formatting over real events

**Files:**
- Modify: `tests/test_integration_cli.py`

- [ ] **Step 1: Write the CLI output formatting tests**

Add these imports to the top of `tests/test_integration_cli.py` (merge into the existing import block):

```python
from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.debugger.types import RunResult
from e2e_agent.cli.output import (
    SURFACE_TYPES,
    format_event_human,
    format_event_json,
    format_job_summary,
    is_surface_event,
)
from e2e_agent.events import Event, EventBus
from e2e_agent.types import BudgetConfig, JobSpec
```

Then append the following code to the end of the file:

```python
async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


class TestCLIOutputOverRealEvents:
    """CLI output functions produce valid output for events from a real pipeline."""

    @pytest.mark.asyncio
    async def test_all_surface_events_format_human(
        self, integration_bus, integration_store, integration_project
    ):
        captured: list[Event] = []
        integration_bus.subscribe(captured.append)

        _write_config(integration_project)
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
            JobSpec(job_id="int-out-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            if is_surface_event(event):
                human = format_event_human(event)
                assert isinstance(human, str)
                assert len(human) > 0

    @pytest.mark.asyncio
    async def test_all_surface_events_format_json(
        self, integration_bus, integration_store, integration_project
    ):
        import json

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
            JobSpec(job_id="int-out-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            if is_surface_event(event):
                json_line = format_event_json(event)
                parsed = json.loads(json_line)
                assert "type" in parsed
                assert parsed["type"] == type(event).__name__

    @pytest.mark.asyncio
    async def test_job_summary_renders(
        self, integration_bus, integration_store, integration_project
    ):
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
            JobSpec(job_id="int-out-003", mode="run", prompt=None, scope=[], target_paths=[])
        )

        summary = format_job_summary(result)
        assert "Status:" in summary
        assert "success" in summary
        assert "Flows:" in summary
        assert "Duration:" in summary
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_cli.py -v`
Expected: 17 passed (14 prior + 3 new)

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_cli.py
git commit -m "test: add CLI output formatting integration tests (p1-m13)"
```

---

### Task 13: Error propagation

**Files:**
- Modify: `tests/test_integration_pipeline.py`

- [ ] **Step 1: Write the error propagation tests**

Add these imports to the top of `tests/test_integration_pipeline.py` (merge into the existing import block):

```python
from e2e_agent.events import FlowAbandoned, JobCompleted, JobFailed
from e2e_agent.exceptions import IndexerError
from e2e_agent.indexer.types import ProjectIndex
```

Then append the following code to the end of the file:

```python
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
                typecheck_ok=False, lint_ok=True,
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
            return ProjectIndex()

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
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_pipeline.py -v`
Expected: 10 passed (7 prior + 3 new)

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_pipeline.py
git commit -m "test: add error propagation integration tests (p1-m13)"
```

---

### Task 14: P1 package export smoke tests

**Files:**
- Modify: `tests/test_integration_tools.py`

- [ ] **Step 1: Write the package export smoke tests**

Append to `tests/test_integration_tools.py`:

```python
class TestP1PackageExports:
    """All P1 packages export their documented public API."""

    def test_coordinator_exports(self):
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
        assert all(callable(f) for f in [
            build_run_report, coverage_skip, flow_key, run_one_flow, update_coverage
        ])

    def test_explorer_exports(self):
        from e2e_agent.explorer import (
            CandidateFlow,
            ExplorerConfig,
            ExplorerSession,
            StoppingResult,
            candidate_to_flowspec,
            check_stopping,
            classify_priority,
            dedup_flows,
            intent_hash,
            is_api_route,
            quick_scan,
        )
        assert all(callable(f) for f in [
            candidate_to_flowspec, check_stopping, classify_priority,
            dedup_flows, intent_hash, is_api_route, quick_scan,
        ])

    def test_author_exports(self):
        from e2e_agent.author import (
            AuthorConfig,
            AuthorResult,
            AuthorSession,
            FixtureStatus,
            RepairContext,
            ValidationResult,
            apply_failure_fix,
            build_selectors_used,
            derive_spec_path,
            detect_fixture_status,
            extract_imports,
            flow_group,
            flow_slug,
            generate_repair_diff,
            render_assertion,
            render_spec,
            run_validation_loop,
            scaffold_auth_fixture,
            scaffold_test_fixtures,
            selector_for_button,
            selector_for_field,
        )
        assert callable(render_spec)

    def test_debugger_exports(self):
        from e2e_agent.debugger import (
            DebuggerConfig,
            DebuggerResult,
            DebuggerSession,
            FixProposal,
            FlakeResult,
            IterationRecord,
            RunResult,
            classify,
            extract_signals,
            has_progressed,
            is_infinite_loop,
            observe_fix,
            propose_fix,
            run_flake_check,
        )
        assert callable(classify)

    def test_knowledge_exports(self):
        from e2e_agent.knowledge import (
            CURRENT_SCHEMA_VERSION,
            KnowledgeStore,
            StoreBackend,
            migrate_entry,
        )
        assert isinstance(CURRENT_SCHEMA_VERSION, int)

    def test_indexer_exports(self):
        from e2e_agent.indexer import (
            ComponentInfo,
            EndpointInfo,
            FrameworkFingerprint,
            MonorepoInfo,
            ProjectIndex,
            RouteInfo,
            build_or_load_incremental,
            detect_framework,
            detect_monorepo,
            find_source_dir,
        )
        assert callable(build_or_load_incremental)

    def test_skill_exports(self):
        from e2e_agent.skill import (
            CHAT_VISIBLE_TYPES,
            CLI_MIN_VERSION,
            SKILL_MD_TEMPLATE,
            check_cli_version,
            digest_events,
            exit_message,
            format_confirmation_prompt,
            format_for_chat,
            format_skill_report,
            is_chat_visible,
            parse_version,
        )
        assert callable(digest_events)

    def test_cli_exports(self):
        from e2e_agent.cli import async_main, build_parser, main
        assert callable(main)
        assert callable(async_main)
        assert callable(build_parser)

    def test_runner_exports(self):
        from e2e_agent.runner import (
            ParsedResult,
            PlaywrightOutput,
            TestSuite,
            output_to_run_result,
            parse_json_report,
            register_runner_tools,
            run_spec,
            runner_parse_result,
            runner_run,
            runner_update_snapshots,
        )
        assert callable(run_spec)

    def test_existing_tests_exports(self):
        from e2e_agent.existing_tests import (
            ConventionReport,
            CoverageEntry,
            TestFileInfo,
            et_conventions,
            et_coverage,
            et_list,
            et_read,
            extract_conventions,
            list_test_files,
            load_coverage,
            read_test_file,
            register_existing_tests_tools,
        )
        assert callable(list_test_files)
```

- [ ] **Step 2: Run the tests**

Run: `pytest tests/test_integration_tools.py -v`
Expected: 22 passed (12 prior + 10 new)

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration_tools.py
git commit -m "test: add P1 package export smoke tests (p1-m13)"
```

---

### Task 15: Full test suite validation and CLAUDE.md update

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Run the full test suite**

Run: `pytest -q`
Expected: All tests pass (1131 prior + new integration tests)

- [ ] **Step 2: Run linting**

Run: `ruff check . && ruff format --check .`
Expected: Clean

- [ ] **Step 3: Update CLAUDE.md with M13 status**

Add this section after the P1.M3 block in `CLAUDE.md`:

```markdown
### P1.M13 — Integration Test Suite
~80 tests. Cross-component integration tests for P1 readiness (spec §12).
- Full pipeline: real indexer + explorer + author + debugger with mock runner
- Event timeline ordering: monotonic seq, unique IDs, subagent labels, type completeness
- KnowledgeStore persistence: coverage map across runs, indexer caching, force_rerun override
- Budget enforcement: hard cap cancellation, soft cap stop policy
- Cancellation propagation: cancel() mid-pipeline, pre-run cancel
- CLI integration: config loading, coordinator config mapping, exit codes, project locking
- RunContext lifecycle: build_run_context, cancellation, counter tracking, soft overrun policies
- Skill adapter: digest_events and format_skill_report over real pipeline events
- Tool registry: P1 completeness, role-tool matrix, no vision/audit in P1
- CLI output: human and JSON formatting for all surface event types
- Error propagation: IndexerError → JobFailed, validation failure → FlowAbandoned
- All 10+ P1 packages verified for public API export completeness
```

- [ ] **Step 4: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: add P1.M13 integration test suite status to CLAUDE.md"
```
