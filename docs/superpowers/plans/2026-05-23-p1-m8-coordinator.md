# P1.M8 Coordinator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the Coordinator -- a deterministic Python orchestrator (no LLM) that manages the full flow lifecycle: receives a JobSpec, builds the index, runs Explorer to discover flows, dispatches each flow through Author then Debugger sequentially (P1 concurrency=1), tracks budgets (tokens + wall time + iterations), handles cancellation, emits lifecycle events, updates the KnowledgeStore coverage_map, and returns a typed JobResult (spec sections 4.2, 4.5, 4.6).

**Architecture:** The Coordinator is a Python package at `e2e_agent/coordinator/`. It consists of six modules: `types.py` (CoordinatorConfig, JobResult), `budgets.py` (BudgetLedger with per-subagent token allocation, wall-time tracking, soft/hard caps), `coverage.py` (coverage skip/update against KnowledgeStore), `results.py` (DebuggerResult to RunReport conversion), `dispatch.py` (per-flow Author-then-Debugger pipeline with compile-error bounce-back), and `session.py` (CoordinatorSession.run_job orchestrator). Six new Event subclasses (FlowStarted, FlowCompleted, FlowAbandoned, FlowCancelled, BudgetWarning, BudgetExhausted) integrate with the existing EventBus. Subagent sessions (ExplorerSession, AuthorSession, DebuggerSession) are created internally using injectable factories for testability.

**Tech Stack:** Python 3.11+, asyncio (stdlib), hashlib (stdlib), time (stdlib), itertools (stdlib), existing e2e_agent types/enums/events/config/knowledge/explorer/author/debugger.

---

## File Structure

```
e2e_agent/
  events.py                          -- MODIFY: add FlowStarted, FlowCompleted, FlowAbandoned, FlowCancelled, BudgetWarning, BudgetExhausted
  exceptions.py                      -- MODIFY: add CoordinatorError
  coordinator/
    __init__.py                      -- CREATE: package exports + run_job convenience
    types.py                         -- CREATE: CoordinatorConfig, JobResult
    budgets.py                       -- CREATE: BudgetLedger (token/wall/iteration tracking, soft/hard caps, per-subagent allocation)
    coverage.py                      -- CREATE: coverage_skip, update_coverage, flow_key
    results.py                       -- CREATE: build_run_report (DebuggerResult -> RunReport)
    dispatch.py                      -- CREATE: run_one_flow (Author -> Debugger pipeline + compile-error bounce-back)
    session.py                       -- CREATE: CoordinatorSession.run_job orchestrator

tests/
  conftest.py                        -- MODIFY: add coordinator_config, mock_runner, mock_indexer fixtures
  test_coordinator_types.py          -- CREATE: type construction + defaults
  test_coordinator_events.py         -- CREATE: 6 event subclasses + EventBus emission + CoordinatorError
  test_coordinator_budgets.py        -- CREATE: BudgetLedger token/wall/iteration/cap/allocation/summary tests
  test_coordinator_coverage.py       -- CREATE: coverage_skip + update tests
  test_coordinator_results.py        -- CREATE: DebuggerResult -> RunReport conversion tests
  test_coordinator_dispatch.py       -- CREATE: run_one_flow + bounce-back + cancellation tests
  test_coordinator_session.py        -- CREATE: CoordinatorSession.run_job orchestration tests
  test_coordinator_integration.py    -- CREATE: full pipeline integration tests
```

---

### Task 1: Coordinator types + package scaffold

**Files:**
- Create: `e2e_agent/coordinator/__init__.py`
- Create: `e2e_agent/coordinator/types.py`
- Create: `tests/test_coordinator_types.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_coordinator_types.py`:

```python
"""Tests for Coordinator type construction and defaults."""

from e2e_agent.coordinator.types import CoordinatorConfig, JobResult
from e2e_agent.enums import SelectorStrategy
from e2e_agent.types import BudgetConfig, BudgetUsage, RunReport


def test_coordinator_config_defaults():
    cfg = CoordinatorConfig(
        project_root="/app",
        test_dir="tests",
        base_url="http://localhost:3000",
    )
    assert cfg.project_root == "/app"
    assert cfg.test_dir == "tests"
    assert cfg.base_url == "http://localhost:3000"
    assert cfg.selector_strategy == SelectorStrategy.ROLE_TEXT_THEN_TESTID
    assert cfg.viewports == []
    assert cfg.concurrency == 1
    assert cfg.on_soft_overrun == "stop"
    assert cfg.force_overwrite is False
    assert isinstance(cfg.budgets, BudgetConfig)
    assert cfg.auth_roles == []


def test_coordinator_config_custom():
    cfg = CoordinatorConfig(
        project_root="/custom",
        test_dir="e2e",
        base_url="http://localhost:8080",
        concurrency=3,
        on_soft_overrun="continue_with_topup",
        force_overwrite=True,
    )
    assert cfg.concurrency == 3
    assert cfg.on_soft_overrun == "continue_with_topup"
    assert cfg.force_overwrite is True


def test_coordinator_config_budget_override():
    budgets = BudgetConfig(tokens_per_job=100_000, wall_time_min=10)
    cfg = CoordinatorConfig(
        project_root="/app",
        test_dir="tests",
        base_url="http://localhost:3000",
        budgets=budgets,
    )
    assert cfg.budgets.tokens_per_job == 100_000
    assert cfg.budgets.wall_time_min == 10


def test_job_result_success():
    result = JobResult(
        job_id="job-001",
        status="success",
        results=[],
        budget=BudgetUsage(tokens={}, usd={}, wall_seconds=10.0, iterations=0),
        flows_discovered=5,
        flows_completed=5,
        flows_abandoned=0,
        flows_cancelled=0,
        duration_ms=10000,
    )
    assert result.status == "success"
    assert result.flows_discovered == 5
    assert result.flows_completed == 5


def test_job_result_partial():
    result = JobResult(
        job_id="job-002",
        status="partial",
        results=[],
        budget=BudgetUsage(tokens={}, usd={}, wall_seconds=5.0, iterations=3),
        flows_discovered=10,
        flows_completed=7,
        flows_abandoned=2,
        flows_cancelled=1,
        duration_ms=5000,
    )
    assert result.status == "partial"
    assert result.flows_abandoned == 2
    assert result.flows_cancelled == 1


def test_job_result_failed():
    result = JobResult(
        job_id="job-003",
        status="failed",
        results=[],
        budget=BudgetUsage(tokens={}, usd={}, wall_seconds=1.0, iterations=0),
        flows_discovered=0,
        flows_completed=0,
        flows_abandoned=0,
        flows_cancelled=0,
        duration_ms=1000,
    )
    assert result.status == "failed"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_types.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.coordinator'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/coordinator/__init__.py`:

```python
"""Coordinator: deterministic Python orchestrator managing flow lifecycle (spec section 4.2)."""
```

Create `e2e_agent/coordinator/types.py`:

```python
"""Coordinator-specific types: config and result dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from e2e_agent.enums import SelectorStrategy
from e2e_agent.types import AuthRole, BudgetConfig, BudgetUsage, RunReport, Viewport


@dataclass
class CoordinatorConfig:
    """Coordinator configuration derived from ProjectConfig + JobSpec."""

    project_root: str
    test_dir: str
    base_url: str
    selector_strategy: SelectorStrategy = SelectorStrategy.ROLE_TEXT_THEN_TESTID
    viewports: list[Viewport] = field(default_factory=list)
    budgets: BudgetConfig = field(default_factory=BudgetConfig)
    auth_roles: list[AuthRole] = field(default_factory=list)
    concurrency: int = 1
    on_soft_overrun: Literal["stop", "continue_with_topup", "continue_unbounded"] = "stop"
    force_overwrite: bool = False


@dataclass
class JobResult:
    """Final result of a Coordinator run_job invocation."""

    job_id: str
    status: Literal["success", "partial", "failed"]
    results: list[RunReport]
    budget: BudgetUsage
    flows_discovered: int
    flows_completed: int
    flows_abandoned: int
    flows_cancelled: int
    duration_ms: int
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_coordinator_types.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/coordinator/__init__.py e2e_agent/coordinator/types.py tests/test_coordinator_types.py
git commit -m "feat: add Coordinator types and package scaffold"
```

---

### Task 2: Coordinator lifecycle events + CoordinatorError

**Files:**
- Modify: `e2e_agent/events.py`
- Modify: `e2e_agent/exceptions.py`
- Create: `tests/test_coordinator_events.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_coordinator_events.py`:

```python
"""Tests for Coordinator lifecycle events and CoordinatorError."""

from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    EventBus,
    FlowAbandoned,
    FlowCancelled,
    FlowCompleted,
    FlowStarted,
)
from e2e_agent.exceptions import CoordinatorError, E2eAgentError


class TestFlowStarted:
    def test_construction(self):
        e = FlowStarted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id="flow-1", subagent="coordinator", timestamp=0.0, level="info",
            flow_title="Login flow", priority="p0", mode="new",
        )
        assert e.flow_title == "Login flow"
        assert e.priority == "p0"
        assert e.mode == "new"

    def test_defaults(self):
        e = FlowStarted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id="flow-1", subagent="coordinator", timestamp=0.0, level="info",
        )
        assert e.flow_title == ""
        assert e.priority == ""
        assert e.mode == "new"


class TestFlowCompleted:
    def test_green(self):
        e = FlowCompleted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id="flow-1", subagent="coordinator", timestamp=0.0, level="info",
            status="green", iterations=3, duration_ms=5000,
        )
        assert e.status == "green"
        assert e.iterations == 3
        assert e.duration_ms == 5000

    def test_abandoned(self):
        e = FlowCompleted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id="flow-1", subagent="coordinator", timestamp=0.0, level="warn",
            status="abandoned", iterations=8, duration_ms=30000,
        )
        assert e.status == "abandoned"


class TestFlowAbandoned:
    def test_file_conflict(self):
        e = FlowAbandoned(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id="flow-1", subagent="coordinator", timestamp=0.0, level="warn",
            reason="file_conflict",
        )
        assert e.reason == "file_conflict"

    def test_compile_error(self):
        e = FlowAbandoned(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id="flow-1", subagent="coordinator", timestamp=0.0, level="warn",
            reason="compile_error",
        )
        assert e.reason == "compile_error"


class TestFlowCancelled:
    def test_user_cancelled(self):
        e = FlowCancelled(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id="flow-1", subagent="coordinator", timestamp=0.0, level="warn",
            reason="user_cancelled",
        )
        assert e.reason == "user_cancelled"

    def test_budget_exhausted(self):
        e = FlowCancelled(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id="flow-1", subagent="coordinator", timestamp=0.0, level="warn",
            reason="budget_exhausted",
        )
        assert e.reason == "budget_exhausted"


class TestBudgetWarning:
    def test_construction(self):
        e = BudgetWarning(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id=None, subagent="coordinator", timestamp=0.0, level="warn",
            tokens_used=400_000, tokens_limit=500_000,
            wall_seconds=600.0, wall_limit_s=1800.0,
        )
        assert e.tokens_used == 400_000
        assert e.tokens_limit == 500_000
        assert e.wall_seconds == 600.0
        assert e.wall_limit_s == 1800.0


class TestBudgetExhausted:
    def test_tokens(self):
        e = BudgetExhausted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id=None, subagent="coordinator", timestamp=0.0, level="error",
            tokens_used=500_000, tokens_limit=500_000,
            wall_seconds=300.0, wall_limit_s=1800.0, reason="tokens",
        )
        assert e.reason == "tokens"

    def test_wall_time(self):
        e = BudgetExhausted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id=None, subagent="coordinator", timestamp=0.0, level="error",
            tokens_used=100_000, tokens_limit=500_000,
            wall_seconds=1800.0, wall_limit_s=1800.0, reason="wall_time",
        )
        assert e.reason == "wall_time"


class TestEventBusEmission:
    def test_flow_started_emission(self, bus):
        captured = []
        bus.subscribe(captured.append)
        bus.emit(FlowStarted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id="f-1", subagent="coordinator", timestamp=0.0, level="info",
            flow_title="Test", priority="p0", mode="new",
        ))
        assert len(captured) == 1
        assert isinstance(captured[0], FlowStarted)
        assert captured[0].flow_title == "Test"

    def test_flow_completed_emission(self, bus):
        captured = []
        bus.subscribe(captured.append)
        bus.emit(FlowCompleted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id="f-1", subagent="coordinator", timestamp=0.0, level="info",
            status="green", iterations=2, duration_ms=3000,
        ))
        assert len(captured) == 1
        assert isinstance(captured[0], FlowCompleted)

    def test_budget_exhausted_emission(self, bus):
        captured = []
        bus.subscribe(captured.append)
        bus.emit(BudgetExhausted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id=None, subagent="coordinator", timestamp=0.0, level="error",
            tokens_used=500_000, tokens_limit=500_000,
            wall_seconds=100.0, wall_limit_s=1800.0, reason="tokens",
        ))
        assert len(captured) == 1
        assert isinstance(captured[0], BudgetExhausted)


class TestCoordinatorError:
    def test_is_e2e_agent_error(self):
        err = CoordinatorError("test error")
        assert isinstance(err, E2eAgentError)
        assert str(err) == "test error"

    def test_raise_and_catch(self):
        try:
            raise CoordinatorError("coordinator failed")
        except E2eAgentError as e:
            assert "coordinator failed" in str(e)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_events.py -v`
Expected: FAIL with `ImportError: cannot import name 'FlowStarted' from 'e2e_agent.events'`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/events.py` (after the `FilePatched` class, before the `logger` line):

```python
@dataclass
class FlowStarted(Event):
    """Emitted when a flow begins processing through Author -> Debugger (spec section 7.2)."""

    flow_title: str = ""
    priority: str = ""
    mode: str = "new"


@dataclass
class FlowCompleted(Event):
    """Emitted when a flow finishes with a RunReport (spec section 7.2)."""

    status: str = ""
    iterations: int = 0
    duration_ms: int = 0


@dataclass
class FlowAbandoned(Event):
    """Emitted when a flow ends without a RunReport (spec section 7.2)."""

    reason: str = ""


@dataclass
class FlowCancelled(Event):
    """Emitted when a flow is cancelled before processing (spec section 7.2)."""

    reason: str = ""


@dataclass
class BudgetWarning(Event):
    """Emitted when the soft budget cap is reached (spec section 4.6)."""

    tokens_used: int = 0
    tokens_limit: int = 0
    wall_seconds: float = 0.0
    wall_limit_s: float = 0.0


@dataclass
class BudgetExhausted(Event):
    """Emitted when the hard budget cap is reached (spec section 4.6)."""

    tokens_used: int = 0
    tokens_limit: int = 0
    wall_seconds: float = 0.0
    wall_limit_s: float = 0.0
    reason: str = ""
```

Add to `e2e_agent/exceptions.py` (after `IndexerError`):

```python
class CoordinatorError(E2eAgentError):
    """Raised when the Coordinator encounters an unrecoverable failure."""
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_coordinator_events.py -v`
Expected: 16 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/events.py e2e_agent/exceptions.py tests/test_coordinator_events.py
git commit -m "feat: add Coordinator lifecycle events and CoordinatorError"
```

---

### Task 3: BudgetLedger -- token + wall time + soft/hard caps

**Files:**
- Create: `e2e_agent/coordinator/budgets.py`
- Create: `tests/test_coordinator_budgets.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_coordinator_budgets.py`:

```python
"""Tests for BudgetLedger token/wall-time tracking and cap checks."""

import time

from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.types import BudgetConfig


class TestBudgetLedgerConstruction:
    def test_default_config(self):
        ledger = BudgetLedger(BudgetConfig())
        assert ledger.tokens_total == 0
        assert ledger.wall_seconds >= 0.0
        assert not ledger.exhausted_soft()
        assert not ledger.exhausted_hard()

    def test_custom_config(self):
        cfg = BudgetConfig(tokens_per_job=100_000, wall_time_min=5)
        ledger = BudgetLedger(cfg)
        assert ledger.tokens_total == 0


class TestTokenTracking:
    def test_record_tokens(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_tokens("explorer", 1000)
        assert ledger.tokens_total == 1000
        assert ledger.subagent_tokens("explorer") == 1000

    def test_record_tokens_multiple_subagents(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_tokens("explorer", 500)
        ledger.record_tokens("author", 1000)
        ledger.record_tokens("debugger", 2000)
        assert ledger.tokens_total == 3500
        assert ledger.subagent_tokens("explorer") == 500
        assert ledger.subagent_tokens("author") == 1000
        assert ledger.subagent_tokens("debugger") == 2000

    def test_record_tokens_accumulates(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_tokens("author", 100)
        ledger.record_tokens("author", 200)
        assert ledger.subagent_tokens("author") == 300

    def test_subagent_tokens_unknown(self):
        ledger = BudgetLedger(BudgetConfig())
        assert ledger.subagent_tokens("unknown") == 0


class TestSoftCap:
    def test_not_exhausted_below_80pct(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("author", 799)
        assert not ledger.exhausted_soft()

    def test_exhausted_at_80pct(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("author", 800)
        assert ledger.exhausted_soft()

    def test_exhausted_above_80pct(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("author", 900)
        assert ledger.exhausted_soft()


class TestHardCap:
    def test_not_exhausted_below_100pct(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("author", 999)
        assert not ledger.exhausted_hard()

    def test_exhausted_at_100pct(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("author", 1000)
        assert ledger.exhausted_hard()

    def test_zero_wall_time_means_no_limit(self):
        cfg = BudgetConfig(tokens_per_job=1_000_000, wall_time_min=0)
        ledger = BudgetLedger(cfg)
        assert not ledger.exhausted_hard()

    def test_not_exhausted_wall_time_within_budget(self):
        cfg = BudgetConfig(tokens_per_job=1_000_000, wall_time_min=30)
        ledger = BudgetLedger(cfg)
        assert not ledger.exhausted_hard()


class TestWallTime:
    def test_wall_seconds_increases(self):
        ledger = BudgetLedger(BudgetConfig())
        t1 = ledger.wall_seconds
        time.sleep(0.01)
        t2 = ledger.wall_seconds
        assert t2 > t1

    def test_wall_limit_seconds(self):
        cfg = BudgetConfig(wall_time_min=10)
        ledger = BudgetLedger(cfg)
        assert ledger.wall_limit_s == 600.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_budgets.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.coordinator.budgets'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/coordinator/budgets.py`:

```python
"""BudgetLedger: mutable per-job usage tracker (spec section 4.6)."""

from __future__ import annotations

import time

from e2e_agent.types import BudgetConfig

SOFT_CAP_PCT = 0.80

SUBAGENT_ALLOCATION = {
    "explorer": 0.20,
    "author": 0.35,
    "debugger": 0.45,
}


class BudgetLedger:
    """Tracks token, wall-time, and iteration usage with soft/hard cap checks."""

    def __init__(self, config: BudgetConfig) -> None:
        self._config = config
        self._tokens: dict[str, int] = {}
        self._iterations: dict[str, int] = {}
        self._start_time = time.monotonic()

    @property
    def tokens_total(self) -> int:
        return sum(self._tokens.values())

    @property
    def wall_seconds(self) -> float:
        return time.monotonic() - self._start_time

    @property
    def wall_limit_s(self) -> float:
        return self._config.wall_time_min * 60.0

    def record_tokens(self, subagent: str, tokens: int) -> None:
        self._tokens[subagent] = self._tokens.get(subagent, 0) + tokens

    def subagent_tokens(self, subagent: str) -> int:
        return self._tokens.get(subagent, 0)

    def exhausted_soft(self) -> bool:
        return self.tokens_total >= int(self._config.tokens_per_job * SOFT_CAP_PCT)

    def exhausted_hard(self) -> bool:
        if self.tokens_total >= self._config.tokens_per_job:
            return True
        if self.wall_limit_s > 0 and self.wall_seconds >= self.wall_limit_s:
            return True
        return False
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_coordinator_budgets.py -v`
Expected: 14 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/coordinator/budgets.py tests/test_coordinator_budgets.py
git commit -m "feat: add BudgetLedger with token/wall-time tracking and caps"
```

---

### Task 4: BudgetLedger -- per-subagent allocation + iteration tracking + summary

**Files:**
- Modify: `e2e_agent/coordinator/budgets.py`
- Modify: `tests/test_coordinator_budgets.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_coordinator_budgets.py`:

```python
from e2e_agent.types import BudgetUsage


class TestSubagentAllocation:
    def test_explorer_allocation(self):
        cfg = BudgetConfig(tokens_per_job=100_000)
        ledger = BudgetLedger(cfg)
        assert ledger.subagent_allocation("explorer") == 20_000

    def test_author_allocation(self):
        cfg = BudgetConfig(tokens_per_job=100_000)
        ledger = BudgetLedger(cfg)
        assert ledger.subagent_allocation("author") == 35_000

    def test_debugger_allocation(self):
        cfg = BudgetConfig(tokens_per_job=100_000)
        ledger = BudgetLedger(cfg)
        assert ledger.subagent_allocation("debugger") == 45_000

    def test_unknown_subagent_allocation(self):
        ledger = BudgetLedger(BudgetConfig())
        assert ledger.subagent_allocation("unknown") == 0

    def test_subagent_exhausted(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("explorer", 200)
        assert ledger.subagent_exhausted("explorer")

    def test_subagent_not_exhausted(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("explorer", 100)
        assert not ledger.subagent_exhausted("explorer")


class TestIterationTracking:
    def test_record_iteration(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_iteration("flow-1")
        assert ledger.flow_iterations("flow-1") == 1

    def test_record_iteration_accumulates(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-1")
        assert ledger.flow_iterations("flow-1") == 3

    def test_flow_iterations_unknown(self):
        ledger = BudgetLedger(BudgetConfig())
        assert ledger.flow_iterations("unknown") == 0

    def test_flow_iterations_exhausted(self):
        cfg = BudgetConfig(iterations_per_flow=3)
        ledger = BudgetLedger(cfg)
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-1")
        assert ledger.flow_iterations_exhausted("flow-1")

    def test_flow_iterations_not_exhausted(self):
        cfg = BudgetConfig(iterations_per_flow=8)
        ledger = BudgetLedger(cfg)
        ledger.record_iteration("flow-1")
        assert not ledger.flow_iterations_exhausted("flow-1")

    def test_multiple_flows(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-2")
        ledger.record_iteration("flow-2")
        assert ledger.flow_iterations("flow-1") == 1
        assert ledger.flow_iterations("flow-2") == 2


class TestSummary:
    def test_empty_summary(self):
        ledger = BudgetLedger(BudgetConfig())
        summary = ledger.summary()
        assert isinstance(summary, BudgetUsage)
        assert summary.tokens == {}
        assert summary.usd == {}
        assert summary.wall_seconds >= 0.0
        assert summary.iterations == 0

    def test_summary_with_usage(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_tokens("explorer", 100)
        ledger.record_tokens("author", 200)
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-2")
        summary = ledger.summary()
        assert summary.tokens == {"explorer": 100, "author": 200}
        assert summary.iterations == 2
        assert summary.wall_seconds >= 0.0

    def test_summary_usd_placeholder(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_tokens("explorer", 100)
        summary = ledger.summary()
        assert summary.usd == {"explorer": 0.0}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_budgets.py::TestSubagentAllocation -v`
Expected: FAIL with `AttributeError: 'BudgetLedger' object has no attribute 'subagent_allocation'`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/coordinator/budgets.py` (inside the `BudgetLedger` class):

```python
    def subagent_allocation(self, subagent: str) -> int:
        ratio = SUBAGENT_ALLOCATION.get(subagent, 0.0)
        return int(self._config.tokens_per_job * ratio)

    def subagent_exhausted(self, subagent: str) -> bool:
        return self.subagent_tokens(subagent) >= self.subagent_allocation(subagent)

    def record_iteration(self, flow_id: str) -> None:
        self._iterations[flow_id] = self._iterations.get(flow_id, 0) + 1

    def flow_iterations(self, flow_id: str) -> int:
        return self._iterations.get(flow_id, 0)

    def flow_iterations_exhausted(self, flow_id: str) -> bool:
        return self.flow_iterations(flow_id) >= self._config.iterations_per_flow

    def summary(self) -> BudgetUsage:
        from e2e_agent.types import BudgetUsage

        return BudgetUsage(
            tokens=dict(self._tokens),
            usd={k: 0.0 for k in self._tokens},
            wall_seconds=self.wall_seconds,
            iterations=sum(self._iterations.values()),
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_coordinator_budgets.py -v`
Expected: 27 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/coordinator/budgets.py tests/test_coordinator_budgets.py
git commit -m "feat: add BudgetLedger per-subagent allocation, iteration tracking, and summary"
```

---

### Task 5: Coverage skip + update

**Files:**
- Create: `e2e_agent/coordinator/coverage.py`
- Create: `tests/test_coordinator_coverage.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_coordinator_coverage.py`:

```python
"""Tests for coverage skip and update logic."""

from e2e_agent.coordinator.coverage import coverage_skip, flow_key, update_coverage
from e2e_agent.enums import EntryKind
from e2e_agent.types import FlowSpec


def _make_flow(flow_id: str = "flow-1", title: str = "Login", url: str = "http://localhost:3000/login") -> FlowSpec:
    return FlowSpec(
        id=flow_id,
        title=title,
        start_url=url,
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=["visible login form"],
        related_routes=["/login"],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )


class TestFlowKey:
    def test_deterministic(self):
        flow = _make_flow()
        assert flow_key(flow) == flow_key(flow)

    def test_different_flows_different_keys(self):
        f1 = _make_flow(title="Login")
        f2 = _make_flow(title="Signup")
        assert flow_key(f1) != flow_key(f2)

    def test_key_is_16_chars(self):
        flow = _make_flow()
        assert len(flow_key(flow)) == 16


class TestCoverageSkip:
    def test_no_store(self):
        flow = _make_flow()
        assert not coverage_skip(flow, None)

    def test_no_coverage_entry(self, knowledge_store):
        flow = _make_flow()
        assert not coverage_skip(flow, knowledge_store)

    def test_flow_not_in_coverage(self, knowledge_store):
        flow = _make_flow()
        knowledge_store.put(
            EntryKind.COVERAGE_MAP, "coverage", sha="abc",
            payload={"green": {"other_key": "other_flow"}},
        )
        assert not coverage_skip(flow, knowledge_store)

    def test_flow_in_coverage(self, knowledge_store):
        flow = _make_flow()
        key = flow_key(flow)
        knowledge_store.put(
            EntryKind.COVERAGE_MAP, "coverage", sha="abc",
            payload={"green": {key: flow.id}},
        )
        assert coverage_skip(flow, knowledge_store)

    def test_force_rerun_overrides(self, knowledge_store):
        flow = _make_flow()
        key = flow_key(flow)
        knowledge_store.put(
            EntryKind.COVERAGE_MAP, "coverage", sha="abc",
            payload={"green": {key: flow.id}},
        )
        assert not coverage_skip(flow, knowledge_store, force_rerun=True)


class TestUpdateCoverage:
    def test_update_green(self, knowledge_store):
        flow = _make_flow()
        update_coverage(flow, knowledge_store, "green")
        entry = knowledge_store.get(EntryKind.COVERAGE_MAP, "coverage")
        assert entry is not None
        key = flow_key(flow)
        assert key in entry.payload["green"]

    def test_update_non_green_no_op(self, knowledge_store):
        flow = _make_flow()
        update_coverage(flow, knowledge_store, "red")
        entry = knowledge_store.get(EntryKind.COVERAGE_MAP, "coverage")
        assert entry is None

    def test_update_no_store(self):
        flow = _make_flow()
        update_coverage(flow, None, "green")

    def test_update_appends_to_existing(self, knowledge_store):
        f1 = _make_flow(flow_id="f1", title="Login")
        f2 = _make_flow(flow_id="f2", title="Signup")
        update_coverage(f1, knowledge_store, "green")
        update_coverage(f2, knowledge_store, "green")
        entry = knowledge_store.get(EntryKind.COVERAGE_MAP, "coverage")
        assert entry is not None
        assert len(entry.payload["green"]) == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_coverage.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.coordinator.coverage'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/coordinator/coverage.py`:

```python
"""Coverage skip/update logic against KnowledgeStore (spec section 4.2, 4.5)."""

from __future__ import annotations

import hashlib

from e2e_agent.enums import EntryKind
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import FlowSpec


def flow_key(flow: FlowSpec) -> str:
    raw = f"{flow.start_url}|{flow.title}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def coverage_skip(
    flow: FlowSpec,
    store: KnowledgeStore | None,
    force_rerun: bool = False,
) -> bool:
    if force_rerun:
        return False
    if store is None:
        return False
    entry = store.get(EntryKind.COVERAGE_MAP, "coverage")
    if entry is None:
        return False
    green = entry.payload.get("green", {})
    return flow_key(flow) in green


def update_coverage(
    flow: FlowSpec,
    store: KnowledgeStore | None,
    status: str,
) -> None:
    if store is None:
        return
    if status != "green":
        return
    key = flow_key(flow)
    entry = store.get(EntryKind.COVERAGE_MAP, "coverage")
    if entry is None:
        green = {key: flow.id}
        store.put(
            EntryKind.COVERAGE_MAP,
            "coverage",
            sha=key,
            payload={"green": green, "hashes": list(green.keys())},
        )
    else:
        green = dict(entry.payload.get("green", {}))
        green[key] = flow.id
        store.put(
            EntryKind.COVERAGE_MAP,
            "coverage",
            sha=key,
            payload={"green": green, "hashes": list(green.keys())},
            expected_version=entry.version_counter,
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_coordinator_coverage.py -v`
Expected: 11 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/coordinator/coverage.py tests/test_coordinator_coverage.py
git commit -m "feat: add coverage skip and update logic"
```

---

### Task 6: Result conversion (DebuggerResult -> RunReport)

**Files:**
- Create: `e2e_agent/coordinator/results.py`
- Create: `tests/test_coordinator_results.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_coordinator_results.py`:

```python
"""Tests for DebuggerResult -> RunReport conversion."""

from e2e_agent.coordinator.results import build_run_report
from e2e_agent.debugger.types import DebuggerResult
from e2e_agent.enums import FailureKind
from e2e_agent.types import BudgetUsage, ClassifiedFailure, FlowSpec


def _make_flow(flow_id: str = "flow-1") -> FlowSpec:
    return FlowSpec(
        id=flow_id,
        title="Login flow",
        start_url="http://localhost:3000/login",
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=[],
        related_routes=[],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )


def _make_budget() -> BudgetUsage:
    return BudgetUsage(tokens={"author": 100, "debugger": 200}, usd={}, wall_seconds=5.0, iterations=2)


class TestBuildRunReport:
    def test_green_result(self):
        flow = _make_flow()
        result = DebuggerResult(
            ok=True, status="green", iterations=2,
            flake_runs_passed=3, final_content="test code",
            final_path="tests/login.spec.ts", duration_ms=5000,
        )
        report = build_run_report(flow, result, _make_budget())
        assert report.flow_id == "flow-1"
        assert report.status == "green"
        assert report.iterations == 2
        assert report.flake_runs_passed == 3
        assert report.final_path == "tests/login.spec.ts"
        assert report.duration_ms == 5000
        assert report.failure is None

    def test_red_result(self):
        flow = _make_flow()
        failure = ClassifiedFailure(
            kind=FailureKind.SELECTOR_NOT_FOUND,
            confidence=0.9,
            rationale="element not found",
            suggested_fix="selector_swap",
        )
        result = DebuggerResult(
            ok=False, status="red", iterations=8,
            final_content="code", final_path="tests/login.spec.ts",
            failure_summary=[failure], duration_ms=30000,
            abandon_reason="max_iterations_exhausted",
        )
        report = build_run_report(flow, result, _make_budget())
        assert report.status == "red"
        assert report.failure is not None
        assert len(report.failure.classes) == 1
        assert report.failure.classes[0].kind == FailureKind.SELECTOR_NOT_FOUND

    def test_flaky_result(self):
        flow = _make_flow()
        result = DebuggerResult(
            ok=False, status="flaky", iterations=3,
            flake_runs_passed=2, final_content="code",
            final_path="tests/login.spec.ts", duration_ms=10000,
        )
        report = build_run_report(flow, result, _make_budget())
        assert report.status == "flaky"
        assert report.flake_runs_passed == 2

    def test_abandoned_result(self):
        flow = _make_flow()
        result = DebuggerResult(
            ok=False, status="abandoned", iterations=5,
            abandon_reason="infinite_loop", duration_ms=20000,
        )
        report = build_run_report(flow, result, _make_budget())
        assert report.status == "abandoned"
        assert report.failure is None

    def test_test_id_deterministic(self):
        flow = _make_flow()
        result = DebuggerResult(
            ok=True, status="green", iterations=1,
            final_path="tests/login.spec.ts", duration_ms=1000,
        )
        r1 = build_run_report(flow, result, _make_budget())
        r2 = build_run_report(flow, result, _make_budget())
        assert r1.test_id == r2.test_id
        assert len(r1.test_id) == 16

    def test_test_id_varies_by_path(self):
        flow = _make_flow()
        r1_result = DebuggerResult(
            ok=True, status="green", iterations=1,
            final_path="tests/a.spec.ts", duration_ms=1000,
        )
        r2_result = DebuggerResult(
            ok=True, status="green", iterations=1,
            final_path="tests/b.spec.ts", duration_ms=1000,
        )
        r1 = build_run_report(flow, r1_result, _make_budget())
        r2 = build_run_report(flow, r2_result, _make_budget())
        assert r1.test_id != r2.test_id

    def test_budget_attached(self):
        flow = _make_flow()
        budget = _make_budget()
        result = DebuggerResult(ok=True, status="green", iterations=1, duration_ms=100)
        report = build_run_report(flow, result, budget)
        assert report.cost is budget

    def test_artifacts_empty(self):
        flow = _make_flow()
        result = DebuggerResult(ok=True, status="green", iterations=1, duration_ms=100)
        report = build_run_report(flow, result, _make_budget())
        assert report.artifacts.screenshots == []
        assert report.artifacts.trace_zip_url is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_results.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.coordinator.results'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/coordinator/results.py`:

```python
"""Convert DebuggerResult to RunReport (spec section 4.3)."""

from __future__ import annotations

import hashlib

from e2e_agent.debugger.types import DebuggerResult
from e2e_agent.types import (
    BudgetUsage,
    FailureSummary,
    FlowSpec,
    RunArtifacts,
    RunReport,
)


def build_run_report(
    flow: FlowSpec,
    result: DebuggerResult,
    budget: BudgetUsage,
) -> RunReport:
    test_id = _compute_test_id(flow.id, result.final_path)

    failure: FailureSummary | None = None
    if result.failure_summary:
        failure = FailureSummary(
            classes=list(result.failure_summary),
            excerpt=result.abandon_reason or result.status,
            suggested_owner="test" if result.status != "abandoned" else "infrastructure",
            screenshot_url=None,
            trace_url=None,
            console_log_url=None,
            network_log_url=None,
            raw_report_url="",
        )

    return RunReport(
        flow_id=flow.id,
        test_id=test_id,
        status=result.status,
        iterations=result.iterations,
        flake_runs_passed=result.flake_runs_passed,
        duration_ms=result.duration_ms,
        playwright_version="unknown",
        final_path=result.final_path,
        failure=failure,
        artifacts=RunArtifacts(
            trace_zip_url=None,
            video_url=None,
            html_report_url=None,
            screenshots=[],
            har_url=None,
            raw_logs_url=None,
        ),
        cost=budget,
        diff_vs_prior_green=None,
    )


def _compute_test_id(flow_id: str, final_path: str | None) -> str:
    raw = f"{flow_id}|{final_path or ''}|unknown"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_coordinator_results.py -v`
Expected: 8 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/coordinator/results.py tests/test_coordinator_results.py
git commit -m "feat: add DebuggerResult to RunReport conversion"
```

---

### Task 7: Flow dispatch (Author -> Debugger pipeline)

**Files:**
- Create: `e2e_agent/coordinator/dispatch.py`
- Create: `tests/test_coordinator_dispatch.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_coordinator_dispatch.py`:

```python
"""Tests for run_one_flow dispatch logic."""

import pytest

from e2e_agent.author.types import AuthorConfig, AuthorResult, ValidationResult
from e2e_agent.author.session import AuthorSession
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.dispatch import run_one_flow
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, DebuggerResult, RunResult
from e2e_agent.enums import ErrorKind, FailureKind
from e2e_agent.events import EventBus, FlowAbandoned, FlowCompleted, FlowStarted
from e2e_agent.types import BudgetConfig, ClassifiedFailure, DraftSpec, FlowSpec


def _make_flow(flow_id: str = "flow-1") -> FlowSpec:
    return FlowSpec(
        id=flow_id,
        title="Login flow",
        start_url="http://localhost:3000/login",
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=["visible login form"],
        related_routes=["/login"],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )


def _make_author(*, ok: bool = True, error: str | None = None) -> AuthorSession:
    async def validator() -> ValidationResult:
        return ValidationResult(typecheck_ok=True, lint_ok=True)

    session = AuthorSession(
        config=AuthorConfig(test_dir="tests", base_url="http://localhost:3000"),
        bus=EventBus(job_id="test"),
        validator=validator if ok else None,
        path_exists=lambda p: False,
    )
    if not ok:
        # Override author_flow to return failure
        original = session.author_flow

        async def failing_author_flow(flow, **kwargs):
            return AuthorResult(
                ok=False,
                error=error or "unknown",
                error_kind=ErrorKind.FORBIDDEN if error == "file_conflict" else ErrorKind.UNKNOWN,
            )

        session.author_flow = failing_author_flow  # type: ignore[assignment]
    return session


def _make_debugger(*, status: str = "green") -> DebuggerSession:
    async def runner(path: str, content: str) -> RunResult:
        if status == "green":
            return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=1000, status="passed")
        return RunResult(exit_code=1, stdout="", stderr="locator not found", duration_ms=2000, status="failed")

    return DebuggerSession(
        config=DebuggerConfig(max_iterations=2, flake_runs=1),
        bus=EventBus(job_id="test"),
        runner=runner,
    )


@pytest.fixture
def dispatch_bus(redactor):
    return EventBus(job_id="dispatch-test", redactor=redactor)


@pytest.fixture
def ledger():
    return BudgetLedger(BudgetConfig())


class TestRunOneFlowHappyPath:
    @pytest.mark.asyncio
    async def test_green_flow(self, dispatch_bus, ledger):
        flow = _make_flow()
        author = _make_author(ok=True)
        debugger = _make_debugger(status="green")

        report, outcome = await run_one_flow(
            flow, author=author, debugger=debugger,
            bus=dispatch_bus, budgets=ledger, mode="run",
        )
        assert outcome == "completed"
        assert report is not None
        assert report.status == "green"
        assert report.flow_id == "flow-1"

    @pytest.mark.asyncio
    async def test_emits_flow_started(self, dispatch_bus, ledger):
        captured = []
        dispatch_bus.subscribe(lambda e: captured.append(e))
        flow = _make_flow()

        await run_one_flow(
            flow, author=_make_author(), debugger=_make_debugger(),
            bus=dispatch_bus, budgets=ledger, mode="run",
        )
        started = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(started) == 1
        assert started[0].flow_title == "Login flow"
        assert started[0].priority == "p0"

    @pytest.mark.asyncio
    async def test_emits_flow_completed(self, dispatch_bus, ledger):
        captured = []
        dispatch_bus.subscribe(lambda e: captured.append(e))
        flow = _make_flow()

        await run_one_flow(
            flow, author=_make_author(), debugger=_make_debugger(),
            bus=dispatch_bus, budgets=ledger, mode="run",
        )
        completed = [e for e in captured if isinstance(e, FlowCompleted)]
        assert len(completed) == 1
        assert completed[0].status == "green"


class TestRunOneFlowAuthorFailure:
    @pytest.mark.asyncio
    async def test_file_conflict_abandons(self, dispatch_bus, ledger):
        flow = _make_flow()
        author = _make_author(ok=False, error="file_conflict")
        debugger = _make_debugger()

        report, outcome = await run_one_flow(
            flow, author=author, debugger=debugger,
            bus=dispatch_bus, budgets=ledger, mode="run",
        )
        assert outcome == "abandoned"
        assert report is None

    @pytest.mark.asyncio
    async def test_file_conflict_emits_abandoned(self, dispatch_bus, ledger):
        captured = []
        dispatch_bus.subscribe(lambda e: captured.append(e))
        flow = _make_flow()

        await run_one_flow(
            flow, author=_make_author(ok=False, error="file_conflict"),
            debugger=_make_debugger(),
            bus=dispatch_bus, budgets=ledger, mode="run",
        )
        abandoned = [e for e in captured if isinstance(e, FlowAbandoned)]
        assert len(abandoned) == 1
        assert abandoned[0].reason == "file_conflict"


class TestRunOneFlowDebuggerOutcomes:
    @pytest.mark.asyncio
    async def test_debugger_red(self, dispatch_bus, ledger):
        flow = _make_flow()
        report, outcome = await run_one_flow(
            flow, author=_make_author(), debugger=_make_debugger(status="red"),
            bus=dispatch_bus, budgets=ledger, mode="run",
        )
        assert outcome == "completed"
        assert report is not None
        assert report.status in ("red", "abandoned")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_dispatch.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.coordinator.dispatch'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/coordinator/dispatch.py`:

```python
"""Per-flow dispatch: Author -> Debugger pipeline (spec section 4.2)."""

from __future__ import annotations

from typing import Literal

from e2e_agent.author.session import AuthorSession
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.results import build_run_report
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.events import EventBus, FlowAbandoned, FlowCompleted, FlowStarted
from e2e_agent.types import FlowSpec, RunReport


async def run_one_flow(
    flow: FlowSpec,
    *,
    author: AuthorSession,
    debugger: DebuggerSession,
    bus: EventBus,
    budgets: BudgetLedger,
    mode: Literal["run", "repair", "explore"] = "run",
    force_overwrite: bool = False,
    max_compile_retries: int = 1,
) -> tuple[RunReport | None, Literal["completed", "abandoned"]]:
    _emit_flow_started(bus, flow, mode)

    author_mode: Literal["new", "repair"] = "repair" if mode == "repair" else "new"
    author_result = await author.author_flow(
        flow, mode=author_mode, force_overwrite=force_overwrite,
    )

    if not author_result.ok and author_result.error == "compile_error" and max_compile_retries > 0:
        author_result = await author.author_flow(
            flow, mode=author_mode, force_overwrite=force_overwrite,
        )

    if not author_result.ok:
        reason = author_result.error or "unknown"
        _emit_flow_abandoned(bus, flow, reason)
        return None, "abandoned"

    draft = author_result.draft
    assert draft is not None

    debugger_result = await debugger.debug_flow(
        spec_path=draft.path,
        spec_content=draft.content,
        flow_id=flow.id,
    )

    if debugger_result.compile_error:
        _emit_flow_abandoned(bus, flow, "compile_error")
        return None, "abandoned"

    report = build_run_report(flow, debugger_result, budgets.summary())
    _emit_flow_completed(bus, flow, report)
    return report, "completed"


def _emit_flow_started(bus: EventBus, flow: FlowSpec, mode: str) -> None:
    bus.emit(FlowStarted(
        event_id="", seq=0, parent_event_id=None, job_id="",
        flow_id=flow.id, subagent="coordinator", timestamp=0.0, level="info",
        flow_title=flow.title, priority=flow.priority,
        mode="new" if mode == "run" else mode,
    ))


def _emit_flow_abandoned(bus: EventBus, flow: FlowSpec, reason: str) -> None:
    bus.emit(FlowAbandoned(
        event_id="", seq=0, parent_event_id=None, job_id="",
        flow_id=flow.id, subagent="coordinator", timestamp=0.0, level="warn",
        reason=reason,
    ))


def _emit_flow_completed(bus: EventBus, flow: FlowSpec, report: RunReport) -> None:
    bus.emit(FlowCompleted(
        event_id="", seq=0, parent_event_id=None, job_id="",
        flow_id=flow.id, subagent="coordinator", timestamp=0.0,
        level="info" if report.status == "green" else "warn",
        status=report.status, iterations=report.iterations,
        duration_ms=report.duration_ms,
    ))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_coordinator_dispatch.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/coordinator/dispatch.py tests/test_coordinator_dispatch.py
git commit -m "feat: add flow dispatch with Author-then-Debugger pipeline"
```

---

### Task 8: Compile error bounce-back

**Files:**
- Modify: `tests/test_coordinator_dispatch.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_coordinator_dispatch.py`:

```python
class TestCompileErrorBounceBack:
    @pytest.mark.asyncio
    async def test_retry_succeeds_on_second_attempt(self, dispatch_bus, ledger):
        """Author fails with compile_error first, succeeds on retry."""
        flow = _make_flow()
        call_count = 0

        async def validator() -> ValidationResult:
            return ValidationResult(typecheck_ok=True, lint_ok=True)

        author = AuthorSession(
            config=AuthorConfig(test_dir="tests", base_url="http://localhost:3000"),
            bus=EventBus(job_id="test"),
            validator=validator,
            path_exists=lambda p: False,
        )
        original = author.author_flow

        async def flaky_author(flow_arg, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return AuthorResult(
                    ok=False, error="compile_error",
                    error_kind=ErrorKind.UNKNOWN, validation_attempts=3,
                )
            return await original(flow_arg, **kwargs)

        author.author_flow = flaky_author  # type: ignore[assignment]

        report, outcome = await run_one_flow(
            flow, author=author, debugger=_make_debugger(),
            bus=dispatch_bus, budgets=ledger, mode="run",
        )
        assert call_count == 2
        assert outcome == "completed"
        assert report is not None

    @pytest.mark.asyncio
    async def test_retry_fails_both_times(self, dispatch_bus, ledger):
        """Author fails compile_error on both attempts -> abandoned."""
        flow = _make_flow()
        author = _make_author(ok=False, error="compile_error")

        report, outcome = await run_one_flow(
            flow, author=author, debugger=_make_debugger(),
            bus=dispatch_bus, budgets=ledger, mode="run",
        )
        assert outcome == "abandoned"
        assert report is None

    @pytest.mark.asyncio
    async def test_no_retry_for_file_conflict(self, dispatch_bus, ledger):
        """file_conflict is not retried."""
        flow = _make_flow()
        call_count = 0

        async def counting_author(flow_arg, **kwargs):
            nonlocal call_count
            call_count += 1
            return AuthorResult(ok=False, error="file_conflict", error_kind=ErrorKind.FORBIDDEN)

        author = _make_author()
        author.author_flow = counting_author  # type: ignore[assignment]

        report, outcome = await run_one_flow(
            flow, author=author, debugger=_make_debugger(),
            bus=dispatch_bus, budgets=ledger, mode="run",
        )
        assert call_count == 1
        assert outcome == "abandoned"

    @pytest.mark.asyncio
    async def test_no_retry_when_max_retries_zero(self, dispatch_bus, ledger):
        """max_compile_retries=0 disables bounce-back."""
        flow = _make_flow()
        call_count = 0

        async def counting_author(flow_arg, **kwargs):
            nonlocal call_count
            call_count += 1
            return AuthorResult(ok=False, error="compile_error", error_kind=ErrorKind.UNKNOWN)

        author = _make_author()
        author.author_flow = counting_author  # type: ignore[assignment]

        report, outcome = await run_one_flow(
            flow, author=author, debugger=_make_debugger(),
            bus=dispatch_bus, budgets=ledger, mode="run",
            max_compile_retries=0,
        )
        assert call_count == 1
        assert outcome == "abandoned"
```

- [ ] **Step 2: Run test to verify it passes**

Run: `pytest tests/test_coordinator_dispatch.py -v`
Expected: 10 passed (existing 6 + 4 new)

The compile-error bounce-back logic was implemented in Task 7's `run_one_flow`. These tests verify it.

- [ ] **Step 3: Commit**

```bash
git add tests/test_coordinator_dispatch.py
git commit -m "test: add compile error bounce-back tests for dispatch"
```

---

### Task 9: Cancellation propagation

**Files:**
- Modify: `tests/test_coordinator_dispatch.py`

This task adds tests verifying that the CoordinatorSession (Task 10) respects cancellation at flow boundaries. The cancellation logic itself lives in session.py, but we first verify the dispatch function handles the `debugger.compile_error` safety net.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_coordinator_dispatch.py`:

```python
class TestDebuggerCompileErrorSafety:
    @pytest.mark.asyncio
    async def test_debugger_compile_error_abandons(self, dispatch_bus, ledger):
        """If Debugger returns compile_error=True, flow is abandoned."""
        flow = _make_flow()
        author = _make_author(ok=True)

        async def compile_error_runner(path: str, content: str) -> RunResult:
            return RunResult(exit_code=0, stdout="", stderr="", duration_ms=0, status="passed")

        debugger = DebuggerSession(
            config=DebuggerConfig(max_iterations=2, flake_runs=1),
            bus=EventBus(job_id="test"),
            runner=compile_error_runner,
        )
        original_debug = debugger.debug_flow

        async def debug_with_compile_error(spec_path, spec_content, flow_id, **kwargs):
            return DebuggerResult(
                ok=False, status="abandoned", iterations=0,
                compile_error=True, abandon_reason="compile_error", duration_ms=0,
            )

        debugger.debug_flow = debug_with_compile_error  # type: ignore[assignment]

        report, outcome = await run_one_flow(
            flow, author=author, debugger=debugger,
            bus=dispatch_bus, budgets=ledger, mode="run",
        )
        assert outcome == "abandoned"
        assert report is None

    @pytest.mark.asyncio
    async def test_debugger_compile_error_emits_abandoned(self, dispatch_bus, ledger):
        captured = []
        dispatch_bus.subscribe(captured.append)
        flow = _make_flow()
        author = _make_author(ok=True)

        async def runner(p, c):
            return RunResult(exit_code=0, stdout="", stderr="", duration_ms=0, status="passed")

        debugger = DebuggerSession(
            config=DebuggerConfig(), bus=EventBus(job_id="test"), runner=runner,
        )

        async def debug_compile_err(spec_path, spec_content, flow_id, **kwargs):
            return DebuggerResult(
                ok=False, status="abandoned", iterations=0,
                compile_error=True, abandon_reason="compile_error", duration_ms=0,
            )

        debugger.debug_flow = debug_compile_err  # type: ignore[assignment]

        await run_one_flow(
            flow, author=author, debugger=debugger,
            bus=dispatch_bus, budgets=ledger, mode="run",
        )
        abandoned = [e for e in captured if isinstance(e, FlowAbandoned)]
        assert len(abandoned) == 1
        assert abandoned[0].reason == "compile_error"
```

- [ ] **Step 2: Run test to verify it passes**

Run: `pytest tests/test_coordinator_dispatch.py -v`
Expected: 12 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_coordinator_dispatch.py
git commit -m "test: add Debugger compile_error safety net tests"
```

---

### Task 10: CoordinatorSession -- run_job orchestrator

**Files:**
- Create: `e2e_agent/coordinator/session.py`
- Create: `tests/test_coordinator_session.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_coordinator_session.py`:

```python
"""Tests for CoordinatorSession.run_job orchestration."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.budgets import BudgetLedger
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
from e2e_agent.types import BudgetConfig, FlowSpec, JobSpec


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
    return ProjectIndex(
        framework=FrameworkFingerprint(name="nextjs", version="14.0.0", router="app"),
        routes=routes or [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/login", file_path="app/login/page.tsx"),
        ],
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
    async def test_indexer_failure_emits_job_failed(self, session_bus, knowledge_store, tmp_project):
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
        result = await session.run_job(_make_job())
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
        result = await session.run_job(_make_job())
        warnings = [e for e in captured if isinstance(e, BudgetWarning)]
        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(warnings) + len(exhausted) >= 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_session.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.coordinator.session'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/coordinator/session.py`:

```python
"""CoordinatorSession: run_job orchestrator (spec section 4.2)."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Literal

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import AuthorConfig, ValidationResult
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.coverage import coverage_skip, update_coverage
from e2e_agent.coordinator.dispatch import run_one_flow
from e2e_agent.coordinator.types import CoordinatorConfig, JobResult
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    EventBus,
    FlowCancelled,
    JobCompleted,
    JobFailed,
    JobStarted,
)
from e2e_agent.exceptions import IndexerError
from e2e_agent.explorer.session import ExplorerSession
from e2e_agent.explorer.types import ExplorerConfig
from e2e_agent.indexer.types import ProjectIndex
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import BudgetUsage, FlowSpec, JobSpec, RunReport


class CoordinatorSession:
    """Deterministic Python orchestrator. Does not invoke Claude."""

    def __init__(
        self,
        config: CoordinatorConfig,
        bus: EventBus,
        store: KnowledgeStore | None = None,
        *,
        indexer: Callable[..., Awaitable[ProjectIndex]] | None = None,
        runner: Callable[[str, str], Awaitable[RunResult]] | None = None,
        validator: Callable[[], Awaitable[ValidationResult]] | None = None,
    ) -> None:
        self._config = config
        self._bus = bus
        self._store = store
        self._indexer = indexer or self._default_indexer
        self._runner = runner
        self._validator = validator
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    async def run_job(self, job: JobSpec) -> JobResult:
        start = time.monotonic()
        self._emit_job_started(job)
        ledger = BudgetLedger(self._config.budgets)

        # Phase 1: Index
        try:
            project_root = Path(self._config.project_root)
            index = await self._indexer(project_root, self._store, self._bus)
        except IndexerError as exc:
            self._emit_job_failed("indexer_unrecoverable", str(exc))
            return self._failed_result(job.job_id, ledger, start)

        # Phase 2: Explore
        flows = await self._discover_flows(index, job)
        if flows is None:
            self._emit_job_failed("exploration_failed", getattr(self, "_last_explore_error", "explorer raised"))
            return self._failed_result(job.job_id, ledger, start)

        # Explore-only mode
        if job.mode == "explore":
            self._emit_job_completed("success", 0, 0.0)
            return JobResult(
                job_id=job.job_id, status="success", results=[],
                budget=ledger.summary(), flows_discovered=len(flows),
                flows_completed=0, flows_abandoned=0, flows_cancelled=0,
                duration_ms=self._elapsed_ms(start),
            )

        if not flows:
            self._emit_job_completed("success", 0, 0.0)
            return JobResult(
                job_id=job.job_id, status="success", results=[],
                budget=ledger.summary(), flows_discovered=0,
                flows_completed=0, flows_abandoned=0, flows_cancelled=0,
                duration_ms=self._elapsed_ms(start),
            )

        # Phase 3: Dispatch
        results, abandoned, cancelled = await self._dispatch_flows(
            flows, job, ledger,
        )

        # Phase 4: Complete
        status = self._compute_status(results, abandoned, cancelled)
        self._emit_job_completed(status, len(results), 0.0)

        return JobResult(
            job_id=job.job_id, status=status, results=results,
            budget=ledger.summary(), flows_discovered=len(flows),
            flows_completed=len(results), flows_abandoned=abandoned,
            flows_cancelled=cancelled,
            duration_ms=self._elapsed_ms(start),
        )

    async def _discover_flows(
        self, index: ProjectIndex, job: JobSpec,
    ) -> list[FlowSpec] | None:
        explorer_store = None if job.force_rerun else self._store
        explorer = ExplorerSession(
            index=index,
            config=ExplorerConfig(
                base_url=self._config.base_url,
                prompt=job.prompt,
                auth_roles=[r.name for r in self._config.auth_roles],
            ),
            bus=self._bus,
            store=explorer_store,
        )
        try:
            return await explorer.discover_all()
        except Exception as exc:
            self._last_explore_error = str(exc)
            return None

    async def _dispatch_flows(
        self,
        flows: list[FlowSpec],
        job: JobSpec,
        ledger: BudgetLedger,
    ) -> tuple[list[RunReport], int, int]:
        results: list[RunReport] = []
        abandoned = 0
        cancelled = 0
        soft_warned = False

        for flow in flows:
            if self._cancelled:
                self._emit_flow_cancelled(flow, "user_cancelled")
                cancelled += 1
                continue

            if ledger.exhausted_hard():
                self._emit_budget_exhausted(ledger)
                self._emit_flow_cancelled(flow, "budget_exhausted")
                cancelled += 1
                continue

            if not soft_warned and ledger.exhausted_soft():
                self._emit_budget_warning(ledger)
                soft_warned = True
                if self._config.on_soft_overrun == "stop":
                    self._cancelled = True
                    self._emit_flow_cancelled(flow, "budget_exhausted")
                    cancelled += 1
                    continue

            if coverage_skip(flow, self._store, job.force_rerun):
                continue

            author = self._build_author()
            debugger = self._build_debugger(ledger)

            report, outcome = await run_one_flow(
                flow, author=author, debugger=debugger,
                bus=self._bus, budgets=ledger,
                mode=job.mode, force_overwrite=self._config.force_overwrite,
            )

            if outcome == "abandoned":
                abandoned += 1
            elif report is not None:
                results.append(report)
                update_coverage(flow, self._store, report.status)

        return results, abandoned, cancelled

    def _build_author(self) -> AuthorSession:
        return AuthorSession(
            config=AuthorConfig(
                test_dir=self._config.test_dir,
                base_url=self._config.base_url,
                selector_strategy=self._config.selector_strategy,
                viewports=self._config.viewports,
            ),
            bus=self._bus,
            validator=self._validator,
        )

    def _build_debugger(self, ledger: BudgetLedger) -> DebuggerSession:
        async def noop_runner(path: str, content: str) -> RunResult:
            return RunResult(
                exit_code=1, stdout="", stderr="no runner configured",
                duration_ms=0, status="error",
            )

        return DebuggerSession(
            config=DebuggerConfig(
                max_iterations=self._config.budgets.iterations_per_flow,
                flake_runs=self._config.budgets.flake_runs,
                per_spec_timeout_s=self._config.budgets.per_spec_exec_timeout_s,
            ),
            bus=self._bus,
            runner=self._runner or noop_runner,
            store=self._store,
        )

    @staticmethod
    async def _default_indexer(
        project_root: Path,
        store: KnowledgeStore | None,
        bus: EventBus | None,
    ) -> ProjectIndex:
        from e2e_agent.indexer import build_or_load_incremental

        return await build_or_load_incremental(project_root, store, bus)

    @staticmethod
    def _compute_status(
        results: list[RunReport], abandoned: int, cancelled: int,
    ) -> Literal["success", "partial", "failed"]:
        if not results and (cancelled > 0 or abandoned > 0):
            return "failed"
        if cancelled > 0 or abandoned > 0:
            return "partial"
        return "success"

    @staticmethod
    def _elapsed_ms(start: float) -> int:
        return int((time.monotonic() - start) * 1000)

    def _failed_result(
        self, job_id: str, ledger: BudgetLedger, start: float,
    ) -> JobResult:
        return JobResult(
            job_id=job_id, status="failed", results=[],
            budget=ledger.summary(), flows_discovered=0,
            flows_completed=0, flows_abandoned=0, flows_cancelled=0,
            duration_ms=self._elapsed_ms(start),
        )

    def _emit_job_started(self, job: JobSpec) -> None:
        self._bus.emit(JobStarted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id=None, subagent="coordinator", timestamp=0.0, level="info",
            mode=job.mode,
        ))

    def _emit_job_completed(
        self, status: str, result_count: int, total_usd: float,
    ) -> None:
        self._bus.emit(JobCompleted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id=None, subagent="coordinator", timestamp=0.0, level="info",
            status=status, result_count=result_count, total_usd=total_usd,
        ))

    def _emit_job_failed(self, reason: str, error: str) -> None:
        self._bus.emit(JobFailed(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id=None, subagent="coordinator", timestamp=0.0, level="error",
            reason=reason, error=error,
        ))

    def _emit_flow_cancelled(self, flow: FlowSpec, reason: str) -> None:
        self._bus.emit(FlowCancelled(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id=flow.id, subagent="coordinator", timestamp=0.0, level="warn",
            reason=reason,
        ))

    def _emit_budget_warning(self, ledger: BudgetLedger) -> None:
        self._bus.emit(BudgetWarning(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id=None, subagent="coordinator", timestamp=0.0, level="warn",
            tokens_used=ledger.tokens_total,
            tokens_limit=self._config.budgets.tokens_per_job,
            wall_seconds=ledger.wall_seconds,
            wall_limit_s=ledger.wall_limit_s,
        ))

    def _emit_budget_exhausted(self, ledger: BudgetLedger) -> None:
        reason = "tokens" if ledger.tokens_total >= self._config.budgets.tokens_per_job else "wall_time"
        self._bus.emit(BudgetExhausted(
            event_id="", seq=0, parent_event_id=None, job_id="",
            flow_id=None, subagent="coordinator", timestamp=0.0, level="error",
            tokens_used=ledger.tokens_total,
            tokens_limit=self._config.budgets.tokens_per_job,
            wall_seconds=ledger.wall_seconds,
            wall_limit_s=ledger.wall_limit_s,
            reason=reason,
        ))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_coordinator_session.py -v`
Expected: 11 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/coordinator/session.py tests/test_coordinator_session.py
git commit -m "feat: add CoordinatorSession with run_job orchestrator"
```

---

### Task 11: Integration tests -- full pipeline

**Files:**
- Create: `tests/test_coordinator_integration.py`

- [ ] **Step 1: Write the integration tests**

Create `tests/test_coordinator_integration.py`:

```python
"""Integration tests for the full Coordinator pipeline."""

import json

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.coverage import flow_key
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig, JobResult
from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import EntryKind
from e2e_agent.events import (
    EventBus,
    FlowAbandoned,
    FlowCompleted,
    FlowStarted,
    JobCompleted,
    JobStarted,
)
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex, RouteInfo
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _failing_runner(path: str, content: str) -> RunResult:
    return RunResult(
        exit_code=1, stdout="", stderr="Error: locator resolved to 0 elements",
        duration_ms=1000, status="failed",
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
                project_root=str(tmp_project), test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(JobSpec(
            job_id="int-001", mode="run", prompt=None, scope=[], target_paths=[],
        ))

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
                project_root=str(tmp_project), test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(JobSpec(
            job_id="int-002", mode="run", prompt=None, scope=[], target_paths=[],
        ))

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
                return RunResult(exit_code=0, stdout="passed", stderr="", duration_ms=500, status="passed")
            return RunResult(
                exit_code=1, stdout="", stderr="locator not found",
                duration_ms=1000, status="failed",
            )

        async def mock_indexer(root, store, bus):
            return _multi_route_index()

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project), test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(iterations_per_flow=3, flake_runs=1),
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=alternating_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(JobSpec(
            job_id="int-003", mode="run", prompt=None, scope=[], target_paths=[],
        ))

        assert result.flows_completed >= 1
        assert result.status in ("success", "partial")


class TestCoverageMapIntegration:
    @pytest.mark.asyncio
    async def test_green_flows_update_coverage(self, integration_bus, knowledge_store, tmp_project):
        async def mock_indexer(root, store, bus):
            return _small_index()

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project), test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(JobSpec(
            job_id="int-004", mode="run", prompt=None, scope=[], target_paths=[],
        ))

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
                project_root=str(tmp_project), test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )

        # First run populates coverage
        await session.run_job(JobSpec(
            job_id="int-005a", mode="run", prompt=None, scope=[], target_paths=[],
        ))

        # Second run -- subscribe to see what happens
        integration_bus.subscribe(captured.append)
        session2 = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(tmp_project), test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result2 = await session2.run_job(JobSpec(
            job_id="int-005b", mode="run", prompt=None, scope=[], target_paths=[],
        ))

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
                project_root=str(tmp_project), test_dir="tests",
                base_url="http://localhost:3000",
            ),
            bus=integration_bus,
            store=knowledge_store,
            indexer=mock_indexer,
            runner=_green_runner,
        )
        result = await session.run_job(JobSpec(
            job_id="int-006", mode="explore", prompt=None, scope=[], target_paths=[],
        ))
        assert result.status == "success"
        assert result.flows_discovered >= 1
        assert result.flows_completed == 0
        assert len(result.results) == 0
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_coordinator_integration.py -v`
Expected: 7 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_coordinator_integration.py
git commit -m "test: add Coordinator integration tests for full pipeline"
```

---

### Task 12: Package exports + conftest fixtures

**Files:**
- Modify: `e2e_agent/coordinator/__init__.py`
- Modify: `tests/conftest.py`

- [ ] **Step 1: Write a smoke test for imports**

Create or append to tests: We verify all public names are importable from the package.

```python
# This test is added at the bottom of tests/test_coordinator_integration.py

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
```

- [ ] **Step 2: Update package exports**

Replace `e2e_agent/coordinator/__init__.py`:

```python
"""Coordinator: deterministic Python orchestrator managing flow lifecycle (spec section 4.2)."""

from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.coverage import coverage_skip, flow_key, update_coverage
from e2e_agent.coordinator.dispatch import run_one_flow
from e2e_agent.coordinator.results import build_run_report
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig, JobResult

__all__ = [
    "BudgetLedger",
    "CoordinatorConfig",
    "CoordinatorSession",
    "JobResult",
    "build_run_report",
    "coverage_skip",
    "flow_key",
    "run_one_flow",
    "update_coverage",
]
```

- [ ] **Step 3: Add conftest fixtures**

Add to `tests/conftest.py`:

```python
from e2e_agent.coordinator.types import CoordinatorConfig


@pytest.fixture
def coordinator_config(tmp_project: Path) -> CoordinatorConfig:
    return CoordinatorConfig(
        project_root=str(tmp_project),
        test_dir="tests",
        base_url="http://localhost:3000",
    )
```

- [ ] **Step 4: Run full test suite**

Run: `pytest tests/test_coordinator_*.py -v`
Expected: All tests pass

Run: `ruff check e2e_agent/coordinator/ && ruff format --check e2e_agent/coordinator/`
Expected: clean

Run: `pytest -q`
Expected: All existing + new tests pass

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/coordinator/__init__.py tests/conftest.py tests/test_coordinator_integration.py
git commit -m "feat: add Coordinator package exports and conftest fixtures"
```
