# P2.M3 Parallel Flows Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the sequential flow dispatch loop in CoordinatorSession with concurrent dispatch via `asyncio.Semaphore` + `asyncio.TaskGroup`, enabling the spec section 4.2 default `concurrency=3` and delivering ~3x job throughput.

**Architecture:** The Coordinator currently dispatches flows one-at-a-time in a `for` loop (`coordinator/session.py:_dispatch_flows`). This milestone introduces: (1) a `FlowQueue` wrapping `asyncio.PriorityQueue` with priority ordering, sentinel termination, and bounded backpressure; (2) a `dispatch_parallel()` function using `asyncio.Semaphore(concurrency)` + `asyncio.TaskGroup` to process up to N flows concurrently; (3) one-shot soft-cap warning coordination across parallel workers. The existing `run_one_flow()` in `dispatch.py` is unchanged -- concurrency is the orchestration layer's concern. asyncio is single-threaded, so shared-state mutations between `await` points are atomic without explicit locks.

**Tech Stack:** Python 3.11+ (`asyncio.TaskGroup`), existing e2e_agent types/events/coordinator/budgets.

---

## File Structure

```
e2e_agent/
  coordinator/
    queue.py                       -- CREATE: FlowQueue (PriorityQueue wrapper + sentinel + backpressure)
    parallel.py                    -- CREATE: dispatch_parallel() using Semaphore + TaskGroup
    budgets.py                     -- MODIFY: add tokens_limit property (1 line)
    session.py                     -- MODIFY: replace _dispatch_flows body with dispatch_parallel call
    __init__.py                    -- MODIFY: export FlowQueue, dispatch_parallel
  cli/
    run_cmd.py                     -- MODIFY: change concurrency=1 to cfg.budgets.concurrency

tests/
  test_coordinator_queue.py        -- CREATE: FlowQueue unit tests
  test_coordinator_parallel.py     -- CREATE: parallel dispatch unit tests
  test_coordinator_session.py      -- MODIFY: add concurrency > 1 session tests
```

---

### Task 1: FlowQueue -- priority ordering, sentinel, qsize

**Files:**
- Create: `e2e_agent/coordinator/queue.py`
- Test: `tests/test_coordinator_queue.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_coordinator_queue.py
"""Tests for FlowQueue priority ordering, sentinel termination, and qsize."""

import asyncio

import pytest

from e2e_agent.coordinator.queue import FlowQueue
from e2e_agent.types import FlowSpec


def _make_flow(flow_id: str, priority: str = "p1") -> FlowSpec:
    return FlowSpec(
        id=flow_id,
        title=f"Test {flow_id}",
        start_url=f"http://localhost/{flow_id}",
        role=None,
        priority=priority,
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=[],
        related_routes=[],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )


class TestFlowQueuePriority:
    @pytest.mark.asyncio
    async def test_p0_before_p1_before_p2(self):
        q = FlowQueue()
        await q.put(_make_flow("f-p2", "p2"))
        await q.put(_make_flow("f-p0", "p0"))
        await q.put(_make_flow("f-p1", "p1"))
        await q.close()

        got = []
        while (flow := await q.get()) is not None:
            got.append(flow.id)
        assert got == ["f-p0", "f-p1", "f-p2"]

    @pytest.mark.asyncio
    async def test_fifo_within_same_priority(self):
        q = FlowQueue()
        await q.put(_make_flow("f-a", "p1"))
        await q.put(_make_flow("f-b", "p1"))
        await q.put(_make_flow("f-c", "p1"))
        await q.close()

        got = []
        while (flow := await q.get()) is not None:
            got.append(flow.id)
        assert got == ["f-a", "f-b", "f-c"]

    @pytest.mark.asyncio
    async def test_mixed_priorities(self):
        q = FlowQueue()
        await q.put(_make_flow("p1-a", "p1"))
        await q.put(_make_flow("p0-a", "p0"))
        await q.put(_make_flow("p2-a", "p2"))
        await q.put(_make_flow("p0-b", "p0"))
        await q.put(_make_flow("p1-b", "p1"))
        await q.close()

        got = []
        while (flow := await q.get()) is not None:
            got.append(flow.id)
        assert got == ["p0-a", "p0-b", "p1-a", "p1-b", "p2-a"]


class TestFlowQueueSentinel:
    @pytest.mark.asyncio
    async def test_close_returns_none(self):
        q = FlowQueue()
        await q.close()
        assert await q.get() is None

    @pytest.mark.asyncio
    async def test_sentinel_is_last(self):
        q = FlowQueue()
        await q.put(_make_flow("f-1", "p0"))
        await q.close()
        flow = await q.get()
        assert flow is not None and flow.id == "f-1"
        assert await q.get() is None

    @pytest.mark.asyncio
    async def test_empty_queue_returns_sentinel_only(self):
        q = FlowQueue()
        await q.close()
        assert await q.get() is None


class TestFlowQueueQsize:
    @pytest.mark.asyncio
    async def test_qsize_tracks_items(self):
        q = FlowQueue()
        assert q.qsize() == 0
        await q.put(_make_flow("f-1"))
        assert q.qsize() == 1
        await q.put(_make_flow("f-2"))
        assert q.qsize() == 2
        await q.get()
        assert q.qsize() == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_coordinator_queue.py -v`
Expected: FAIL -- `ModuleNotFoundError: No module named 'e2e_agent.coordinator.queue'`

- [ ] **Step 3: Write the FlowQueue implementation**

```python
# e2e_agent/coordinator/queue.py
"""FlowQueue: priority-ordered, bounded async queue for flow dispatch (spec section 4.2)."""

from __future__ import annotations

import asyncio
import itertools
from typing import Final

from e2e_agent.types import FlowSpec

_PRIORITY_MAP: Final[dict[str, int]] = {"p0": 0, "p1": 1, "p2": 2}
_SENTINEL_RANK: Final[int] = 99

__all__ = ["FlowQueue"]


class FlowQueue:
    """Bounded async priority queue for FlowSpec dispatch.

    Priority ordering: p0 < p1 < p2 (lower rank = higher priority).
    Within same priority, FIFO by discovery order.
    Sentinel termination: close() enqueues a marker; get() returns None.
    """

    def __init__(self, maxsize: int = 0) -> None:
        self._queue: asyncio.PriorityQueue[tuple[int, int, FlowSpec | None]] = (
            asyncio.PriorityQueue(maxsize=maxsize)
        )
        self._counter = itertools.count()

    async def put(self, flow: FlowSpec) -> None:
        """Enqueue a flow. Blocks if queue is bounded and full."""
        rank = _PRIORITY_MAP.get(flow.priority, 2)
        seq = next(self._counter)
        await self._queue.put((rank, seq, flow))

    async def get(self) -> FlowSpec | None:
        """Dequeue the highest-priority flow, or None if sentinel received."""
        _, _, flow = await self._queue.get()
        return flow

    async def close(self) -> None:
        """Signal no more flows will be added."""
        await self._queue.put((_SENTINEL_RANK, 0, None))

    def qsize(self) -> int:
        """Current number of items (including sentinel if enqueued)."""
        return self._queue.qsize()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_queue.py -v`
Expected: all PASSED

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/coordinator/queue.py tests/test_coordinator_queue.py
git commit -m "feat(p2-m3): add FlowQueue with priority ordering and sentinel termination"
```

---

### Task 2: FlowQueue -- bounded backpressure

**Files:**
- Modify: `tests/test_coordinator_queue.py`
- Verify: `e2e_agent/coordinator/queue.py` (maxsize already wired to PriorityQueue)

- [ ] **Step 1: Write the failing test**

Add to `tests/test_coordinator_queue.py`:

```python
class TestFlowQueueBackpressure:
    @pytest.mark.asyncio
    async def test_bounded_queue_blocks_on_full(self):
        q = FlowQueue(maxsize=2)
        await q.put(_make_flow("f-1"))
        await q.put(_make_flow("f-2"))
        # Queue is full (maxsize=2), put should block
        put_completed = False

        async def delayed_put():
            nonlocal put_completed
            await q.put(_make_flow("f-3"))
            put_completed = True

        task = asyncio.create_task(delayed_put())
        await asyncio.sleep(0.05)
        assert not put_completed, "put should block when queue is full"

        # Drain one item to unblock
        await q.get()
        await asyncio.sleep(0.05)
        assert put_completed, "put should complete after space freed"
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    @pytest.mark.asyncio
    async def test_unbounded_queue_does_not_block(self):
        q = FlowQueue()  # maxsize=0 means unbounded
        for i in range(100):
            await q.put(_make_flow(f"f-{i}"))
        assert q.qsize() == 100
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_queue.py -v`
Expected: all PASSED (backpressure is built into PriorityQueue via maxsize)

- [ ] **Step 3: Commit**

```bash
git add tests/test_coordinator_queue.py
git commit -m "test(p2-m3): add FlowQueue backpressure tests"
```

---

### Task 3: BudgetLedger -- add tokens_limit property

**Files:**
- Modify: `e2e_agent/coordinator/budgets.py`
- Modify: `tests/test_coordinator_budgets.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_coordinator_budgets.py` at the end of `TestBudgetLedgerConstruction`:

```python
    def test_tokens_limit(self):
        cfg = BudgetConfig(tokens_per_job=250_000)
        ledger = BudgetLedger(cfg)
        assert ledger.tokens_limit == 250_000
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_budgets.py::TestBudgetLedgerConstruction::test_tokens_limit -v`
Expected: FAIL -- `AttributeError: 'BudgetLedger' object has no attribute 'tokens_limit'`

- [ ] **Step 3: Add the property to BudgetLedger**

Add after the `wall_limit_s` property in `e2e_agent/coordinator/budgets.py`:

```python
    @property
    def tokens_limit(self) -> int:
        return self._config.tokens_per_job
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_coordinator_budgets.py -v`
Expected: all PASSED

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/coordinator/budgets.py tests/test_coordinator_budgets.py
git commit -m "feat(p2-m3): add tokens_limit property to BudgetLedger"
```

---

### Task 4: dispatch_parallel -- basic single-flow dispatch

**Files:**
- Create: `e2e_agent/coordinator/parallel.py`
- Create: `tests/test_coordinator_parallel.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_coordinator_parallel.py
"""Tests for parallel flow dispatch via Semaphore + TaskGroup."""

import asyncio

import pytest

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import AuthorConfig, ValidationResult
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.parallel import dispatch_parallel
from e2e_agent.coordinator.queue import FlowQueue
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.events import EventBus, FlowCompleted, FlowStarted
from e2e_agent.types import BudgetConfig, FlowSpec


def _make_flow(flow_id: str, priority: str = "p1", tokens: int = 1000) -> FlowSpec:
    return FlowSpec(
        id=flow_id,
        title=f"Test {flow_id}",
        start_url=f"http://localhost/{flow_id}",
        role=None,
        priority=priority,
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=[],
        related_routes=[],
        related_files=[],
        estimated_tokens=tokens,
        tags=[],
    )


async def _passing_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=100, status="passed")


async def _passing_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


def _author_factory(bus: EventBus):
    def build():
        return AuthorSession(
            config=AuthorConfig(test_dir="tests", base_url="http://localhost:3000"),
            bus=bus,
            validator=_passing_validator,
        )
    return build


def _debugger_factory(bus: EventBus, runner=None, store=None):
    def build():
        return DebuggerSession(
            config=DebuggerConfig(),
            bus=bus,
            runner=runner or _passing_runner,
            store=store,
        )
    return build


class TestDispatchParallelBasic:
    @pytest.mark.asyncio
    async def test_single_flow_completes(self, redactor):
        bus = EventBus(job_id="par-test", redactor=redactor)
        captured = []
        bus.subscribe(captured.append)
        ledger = BudgetLedger(BudgetConfig())

        queue = FlowQueue()
        await queue.put(_make_flow("f-1"))
        await queue.close()

        results, abandoned, cancelled = await dispatch_parallel(
            queue,
            concurrency=1,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="stop",
            is_cancelled=lambda: False,
            set_cancelled=lambda: None,
        )

        assert len(results) == 1
        assert results[0].flow_id == "f-1"
        assert abandoned == 0
        assert cancelled == 0
        started = [e for e in captured if isinstance(e, FlowStarted)]
        completed = [e for e in captured if isinstance(e, FlowCompleted)]
        assert len(started) == 1
        assert len(completed) == 1

    @pytest.mark.asyncio
    async def test_multiple_flows_all_complete(self, redactor):
        bus = EventBus(job_id="par-test", redactor=redactor)
        ledger = BudgetLedger(BudgetConfig())

        queue = FlowQueue()
        for i in range(3):
            await queue.put(_make_flow(f"f-{i}"))
        await queue.close()

        results, abandoned, cancelled = await dispatch_parallel(
            queue,
            concurrency=3,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="stop",
            is_cancelled=lambda: False,
            set_cancelled=lambda: None,
        )

        assert len(results) == 3
        assert abandoned == 0
        assert cancelled == 0

    @pytest.mark.asyncio
    async def test_empty_queue_returns_empty(self, redactor):
        bus = EventBus(job_id="par-test", redactor=redactor)
        ledger = BudgetLedger(BudgetConfig())

        queue = FlowQueue()
        await queue.close()

        results, abandoned, cancelled = await dispatch_parallel(
            queue,
            concurrency=3,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="stop",
            is_cancelled=lambda: False,
            set_cancelled=lambda: None,
        )

        assert results == []
        assert abandoned == 0
        assert cancelled == 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_coordinator_parallel.py::TestDispatchParallelBasic -v`
Expected: FAIL -- `ModuleNotFoundError: No module named 'e2e_agent.coordinator.parallel'`

- [ ] **Step 3: Implement dispatch_parallel**

```python
# e2e_agent/coordinator/parallel.py
"""Parallel flow dispatch via Semaphore + TaskGroup (spec section 4.2)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Literal

from e2e_agent.author.session import AuthorSession
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.coverage import coverage_skip, update_coverage
from e2e_agent.coordinator.dispatch import run_one_flow
from e2e_agent.coordinator.queue import FlowQueue
from e2e_agent.coordinator.repair import read_spec_content
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    EventBus,
    FlowCancelled,
)
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import FlowSpec, RunReport

__all__ = ["dispatch_parallel"]


async def dispatch_parallel(
    queue: FlowQueue,
    *,
    concurrency: int,
    build_author: Callable[[], AuthorSession],
    build_debugger: Callable[[], DebuggerSession],
    bus: EventBus,
    ledger: BudgetLedger,
    store: KnowledgeStore | None,
    mode: Literal["run", "repair", "explore"],
    force_overwrite: bool,
    force_rerun: bool,
    on_soft_overrun: Literal["stop", "continue_with_topup", "continue_unbounded"],
    is_cancelled: Callable[[], bool],
    set_cancelled: Callable[[], None],
) -> tuple[list[RunReport], int, int]:
    """Dispatch flows from queue with bounded concurrency.

    Returns (results, abandoned_count, cancelled_count).
    """
    results: list[RunReport] = []
    abandoned = 0
    cancelled = 0
    soft_warned = False
    sem = asyncio.Semaphore(max(concurrency, 1))

    def _cancel_reason() -> str:
        if ledger.exhausted_hard() or ledger.exhausted_soft():
            return "budget_exhausted"
        return "user_cancelled"

    async def worker(flow: FlowSpec) -> None:
        nonlocal abandoned, cancelled, soft_warned

        try:
            async with sem:
                if is_cancelled():
                    _emit_flow_cancelled(bus, flow, _cancel_reason())
                    cancelled += 1
                    return

                if ledger.exhausted_hard():
                    _emit_budget_exhausted(bus, ledger)
                    set_cancelled()
                    _emit_flow_cancelled(bus, flow, "budget_exhausted")
                    cancelled += 1
                    return

                if not soft_warned and ledger.exhausted_soft():
                    soft_warned = True
                    if on_soft_overrun == "stop":
                        _emit_budget_exhausted(bus, ledger)
                        set_cancelled()
                        _emit_flow_cancelled(bus, flow, "budget_exhausted")
                        cancelled += 1
                        return
                    _emit_budget_warning(bus, ledger)

                if coverage_skip(flow, store, force_rerun):
                    return

                author = build_author()
                debugger = build_debugger()

                existing_content: str | None = None
                if mode == "repair" and flow.related_files:
                    existing_content = read_spec_content(flow.related_files[0])

                report, outcome = await run_one_flow(
                    flow,
                    author=author,
                    debugger=debugger,
                    bus=bus,
                    budgets=ledger,
                    mode=mode,
                    force_overwrite=force_overwrite,
                    existing_content=existing_content,
                )

                ledger.record_tokens("author", flow.estimated_tokens // 2)
                ledger.record_tokens("debugger", flow.estimated_tokens // 2)

                if outcome == "abandoned":
                    abandoned += 1
                elif report is not None:
                    results.append(report)
                    update_coverage(flow, store, report.status)

                if not soft_warned and ledger.exhausted_soft():
                    soft_warned = True
                    if on_soft_overrun == "stop":
                        _emit_budget_exhausted(bus, ledger)
                        set_cancelled()
                    else:
                        _emit_budget_warning(bus, ledger)
        except Exception:
            abandoned += 1

    async with asyncio.TaskGroup() as tg:
        while True:
            flow = await queue.get()
            if flow is None:
                break
            if is_cancelled():
                _emit_flow_cancelled(bus, flow, _cancel_reason())
                cancelled += 1
                continue
            tg.create_task(worker(flow))

    return results, abandoned, cancelled


def _budget_exhaustion_reason(ledger: BudgetLedger) -> str:
    if ledger.tokens_total >= ledger.tokens_limit:
        return "tokens"
    if ledger.wall_limit_s > 0 and ledger.wall_seconds >= ledger.wall_limit_s:
        return "wall_time"
    return "soft_cap"


def _emit_flow_cancelled(bus: EventBus, flow: FlowSpec, reason: str) -> None:
    bus.emit(
        FlowCancelled(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=flow.id,
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            reason=reason,
        )
    )


def _emit_budget_exhausted(bus: EventBus, ledger: BudgetLedger) -> None:
    bus.emit(
        BudgetExhausted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="error",
            tokens_used=ledger.tokens_total,
            tokens_limit=ledger.tokens_limit,
            wall_seconds=ledger.wall_seconds,
            wall_limit_s=ledger.wall_limit_s,
            reason=_budget_exhaustion_reason(ledger),
        )
    )


def _emit_budget_warning(bus: EventBus, ledger: BudgetLedger) -> None:
    bus.emit(
        BudgetWarning(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            tokens_used=ledger.tokens_total,
            tokens_limit=ledger.tokens_limit,
            wall_seconds=ledger.wall_seconds,
            wall_limit_s=ledger.wall_limit_s,
        )
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_parallel.py::TestDispatchParallelBasic -v`
Expected: all PASSED

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/coordinator/parallel.py tests/test_coordinator_parallel.py
git commit -m "feat(p2-m3): add dispatch_parallel with basic flow dispatch"
```

---

### Task 5: dispatch_parallel -- concurrent execution via semaphore

**Files:**
- Modify: `tests/test_coordinator_parallel.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_coordinator_parallel.py`:

```python
class TestDispatchParallelConcurrency:
    @pytest.mark.asyncio
    async def test_concurrent_execution_with_semaphore(self, redactor):
        """Verify flows actually execute concurrently by tracking max in-flight count."""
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

        bus = EventBus(job_id="conc-test", redactor=redactor)
        ledger = BudgetLedger(BudgetConfig())

        queue = FlowQueue()
        for i in range(4):
            await queue.put(_make_flow(f"f-{i}"))
        await queue.close()

        results, _, _ = await dispatch_parallel(
            queue,
            concurrency=2,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus, runner=_tracking_runner),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="stop",
            is_cancelled=lambda: False,
            set_cancelled=lambda: None,
        )

        assert len(results) == 4
        assert max_concurrent == 2, f"Expected 2 concurrent, got {max_concurrent}"

    @pytest.mark.asyncio
    async def test_concurrency_one_is_sequential(self, redactor):
        """With concurrency=1, only one flow at a time."""
        max_concurrent = 0
        current_concurrent = 0

        async def _tracking_runner(path: str, content: str) -> RunResult:
            nonlocal max_concurrent, current_concurrent
            current_concurrent += 1
            max_concurrent = max(max_concurrent, current_concurrent)
            await asyncio.sleep(0.02)
            current_concurrent -= 1
            return RunResult(
                exit_code=0, stdout="1 passed", stderr="", duration_ms=20, status="passed"
            )

        bus = EventBus(job_id="seq-test", redactor=redactor)
        ledger = BudgetLedger(BudgetConfig())

        queue = FlowQueue()
        for i in range(3):
            await queue.put(_make_flow(f"f-{i}"))
        await queue.close()

        results, _, _ = await dispatch_parallel(
            queue,
            concurrency=1,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus, runner=_tracking_runner),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="stop",
            is_cancelled=lambda: False,
            set_cancelled=lambda: None,
        )

        assert len(results) == 3
        assert max_concurrent == 1
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_parallel.py::TestDispatchParallelConcurrency -v`
Expected: all PASSED (semaphore already limits concurrency in the implementation)

- [ ] **Step 3: Commit**

```bash
git add tests/test_coordinator_parallel.py
git commit -m "test(p2-m3): add concurrent execution verification tests"
```

---

### Task 6: dispatch_parallel -- hard budget exhaustion cancels remaining

**Files:**
- Modify: `tests/test_coordinator_parallel.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_coordinator_parallel.py`:

```python
from e2e_agent.events import BudgetExhausted, FlowCancelled


class TestDispatchParallelBudget:
    @pytest.mark.asyncio
    async def test_hard_budget_cancels_remaining_flows(self, redactor):
        bus = EventBus(job_id="budget-test", redactor=redactor)
        captured = []
        bus.subscribe(captured.append)
        ledger = BudgetLedger(BudgetConfig(tokens_per_job=100))
        # Pre-exhaust the budget
        ledger.record_tokens("warmup", 100)

        queue = FlowQueue()
        await queue.put(_make_flow("f-1"))
        await queue.put(_make_flow("f-2"))
        await queue.close()

        results, abandoned, cancelled = await dispatch_parallel(
            queue,
            concurrency=2,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="stop",
            is_cancelled=lambda: False,
            set_cancelled=lambda: None,
        )

        assert results == []
        assert cancelled == 2
        cancel_events = [e for e in captured if isinstance(e, FlowCancelled)]
        assert len(cancel_events) == 2
        assert all(e.reason == "budget_exhausted" for e in cancel_events)
        exhausted_events = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(exhausted_events) >= 1
```

- [ ] **Step 2: Run test to verify it passes**

Run: `pytest tests/test_coordinator_parallel.py::TestDispatchParallelBudget -v`
Expected: PASSED

- [ ] **Step 3: Commit**

```bash
git add tests/test_coordinator_parallel.py
git commit -m "test(p2-m3): add budget exhaustion cancellation test"
```

---

### Task 7: dispatch_parallel -- soft cap fires once then stops

**Files:**
- Modify: `tests/test_coordinator_parallel.py`

- [ ] **Step 1: Write the failing test**

Add to `TestDispatchParallelBudget`:

```python
    @pytest.mark.asyncio
    async def test_soft_cap_stop_cancels_after_first(self, redactor):
        bus = EventBus(job_id="soft-test", redactor=redactor)
        captured = []
        bus.subscribe(captured.append)
        cfg = BudgetConfig(tokens_per_job=100)
        ledger = BudgetLedger(cfg)
        # Set tokens to 80% (soft cap)
        ledger.record_tokens("warmup", 80)

        cancelled_flag = False

        def do_cancel():
            nonlocal cancelled_flag
            cancelled_flag = True

        queue = FlowQueue()
        await queue.put(_make_flow("f-1"))
        await queue.put(_make_flow("f-2"))
        await queue.close()

        results, abandoned, cancelled = await dispatch_parallel(
            queue,
            concurrency=1,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="stop",
            is_cancelled=lambda: cancelled_flag,
            set_cancelled=do_cancel,
        )

        assert cancelled >= 1
        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(exhausted) >= 1

    @pytest.mark.asyncio
    async def test_soft_cap_continue_emits_warning(self, redactor):
        from e2e_agent.events import BudgetWarning

        bus = EventBus(job_id="soft-cont-test", redactor=redactor)
        captured = []
        bus.subscribe(captured.append)
        cfg = BudgetConfig(tokens_per_job=100)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("warmup", 80)

        queue = FlowQueue()
        await queue.put(_make_flow("f-1"))
        await queue.close()

        results, _, _ = await dispatch_parallel(
            queue,
            concurrency=1,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="continue_unbounded",
            is_cancelled=lambda: False,
            set_cancelled=lambda: None,
        )

        warnings = [e for e in captured if isinstance(e, BudgetWarning)]
        assert len(warnings) == 1
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_parallel.py::TestDispatchParallelBudget -v`
Expected: all PASSED

- [ ] **Step 3: Commit**

```bash
git add tests/test_coordinator_parallel.py
git commit -m "test(p2-m3): add soft cap one-shot and continue-mode tests"
```

---

### Task 8: dispatch_parallel -- cancellation stops dequeue

**Files:**
- Modify: `tests/test_coordinator_parallel.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_coordinator_parallel.py`:

```python
class TestDispatchParallelCancellation:
    @pytest.mark.asyncio
    async def test_pre_cancelled_skips_all_flows(self, redactor):
        bus = EventBus(job_id="cancel-test", redactor=redactor)
        captured = []
        bus.subscribe(captured.append)
        ledger = BudgetLedger(BudgetConfig())

        queue = FlowQueue()
        await queue.put(_make_flow("f-1"))
        await queue.put(_make_flow("f-2"))
        await queue.close()

        results, abandoned, cancelled = await dispatch_parallel(
            queue,
            concurrency=2,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="stop",
            is_cancelled=lambda: True,
            set_cancelled=lambda: None,
        )

        assert results == []
        assert cancelled == 2
        cancel_events = [e for e in captured if isinstance(e, FlowCancelled)]
        assert len(cancel_events) == 2

    @pytest.mark.asyncio
    async def test_cancel_mid_dispatch(self, redactor):
        """Cancel after first flow starts; remaining flows should be cancelled."""
        bus = EventBus(job_id="mid-cancel-test", redactor=redactor)
        captured = []
        bus.subscribe(captured.append)
        ledger = BudgetLedger(BudgetConfig())
        cancel_flag = False
        flow_count = 0

        async def _cancel_after_first(path: str, content: str) -> RunResult:
            nonlocal cancel_flag, flow_count
            flow_count += 1
            if flow_count >= 1:
                cancel_flag = True
            return RunResult(
                exit_code=0, stdout="1 passed", stderr="", duration_ms=10, status="passed"
            )

        queue = FlowQueue()
        for i in range(3):
            await queue.put(_make_flow(f"f-{i}"))
        await queue.close()

        results, abandoned, cancelled = await dispatch_parallel(
            queue,
            concurrency=1,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus, runner=_cancel_after_first),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="stop",
            is_cancelled=lambda: cancel_flag,
            set_cancelled=lambda: None,
        )

        assert len(results) >= 1
        assert cancelled >= 1
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_parallel.py::TestDispatchParallelCancellation -v`
Expected: all PASSED

- [ ] **Step 3: Commit**

```bash
git add tests/test_coordinator_parallel.py
git commit -m "test(p2-m3): add cancellation tests for parallel dispatch"
```

---

### Task 9: dispatch_parallel -- worker error isolation

**Files:**
- Modify: `tests/test_coordinator_parallel.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_coordinator_parallel.py`:

```python
class TestDispatchParallelErrorIsolation:
    @pytest.mark.asyncio
    async def test_one_worker_error_does_not_abort_others(self, redactor):
        bus = EventBus(job_id="err-test", redactor=redactor)
        ledger = BudgetLedger(BudgetConfig())
        call_count = 0

        async def _failing_on_second(path: str, content: str) -> RunResult:
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise RuntimeError("simulated crash")
            return RunResult(
                exit_code=0, stdout="1 passed", stderr="", duration_ms=10, status="passed"
            )

        queue = FlowQueue()
        for i in range(3):
            await queue.put(_make_flow(f"f-{i}"))
        await queue.close()

        results, abandoned, cancelled = await dispatch_parallel(
            queue,
            concurrency=1,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus, runner=_failing_on_second),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="stop",
            is_cancelled=lambda: False,
            set_cancelled=lambda: None,
        )

        assert len(results) >= 1, "Non-failing flows should still complete"
        assert abandoned >= 1, "The failing flow should be counted as abandoned"
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_parallel.py::TestDispatchParallelErrorIsolation -v`
Expected: PASSED (the try/except in worker catches exceptions and increments abandoned)

- [ ] **Step 3: Commit**

```bash
git add tests/test_coordinator_parallel.py
git commit -m "test(p2-m3): add worker error isolation test"
```

---

### Task 10: dispatch_parallel -- priority ordering preserved

**Files:**
- Modify: `tests/test_coordinator_parallel.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_coordinator_parallel.py`:

```python
class TestDispatchParallelPriority:
    @pytest.mark.asyncio
    async def test_p0_dispatched_before_p2(self, redactor):
        """With concurrency=1, flows should be dispatched in priority order."""
        bus = EventBus(job_id="prio-test", redactor=redactor)
        dispatch_order: list[str] = []

        async def _order_tracking_runner(path: str, content: str) -> RunResult:
            dispatch_order.append(path)
            return RunResult(
                exit_code=0, stdout="1 passed", stderr="", duration_ms=10, status="passed"
            )

        ledger = BudgetLedger(BudgetConfig())

        queue = FlowQueue()
        await queue.put(_make_flow("f-p2", "p2"))
        await queue.put(_make_flow("f-p0", "p0"))
        await queue.put(_make_flow("f-p1", "p1"))
        await queue.close()

        results, _, _ = await dispatch_parallel(
            queue,
            concurrency=1,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus, runner=_order_tracking_runner),
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="stop",
            is_cancelled=lambda: False,
            set_cancelled=lambda: None,
        )

        assert len(results) == 3
        flow_ids = [r.flow_id for r in results]
        assert flow_ids == ["f-p0", "f-p1", "f-p2"]
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_parallel.py::TestDispatchParallelPriority -v`
Expected: PASSED (FlowQueue dequeues in priority order, concurrency=1 ensures sequential execution)

- [ ] **Step 3: Commit**

```bash
git add tests/test_coordinator_parallel.py
git commit -m "test(p2-m3): add priority ordering test for parallel dispatch"
```

---

### Task 11: CoordinatorSession -- wire parallel dispatch

**Files:**
- Modify: `e2e_agent/coordinator/session.py`
- Modify: `tests/test_coordinator_session.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_coordinator_session.py`:

```python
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
```

Add these imports to the top of `tests/test_coordinator_session.py` (merge with existing imports):

```python
import asyncio

from e2e_agent.debugger.types import RunResult
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_session.py::TestRunJobConcurrency -v`
Expected: FAIL -- CoordinatorSession still uses sequential dispatch

- [ ] **Step 3: Replace _dispatch_flows in session.py with parallel dispatch**

In `e2e_agent/coordinator/session.py`:

**Add** these imports at the top:

```python
from e2e_agent.coordinator.parallel import dispatch_parallel
from e2e_agent.coordinator.queue import FlowQueue
```

**Remove** these now-unused imports (they moved to parallel.py):

```python
# REMOVE these lines:
from e2e_agent.coordinator.coverage import coverage_skip, update_coverage
from e2e_agent.coordinator.repair import read_spec_content
```

And remove `FlowCancelled`, `BudgetExhausted`, `BudgetWarning` from the events import (keep the others).

**Replace** the `_dispatch_flows` method:

```python
    async def _dispatch_flows(
        self,
        flows: list[FlowSpec],
        job: JobSpec,
        ledger: BudgetLedger,
    ) -> tuple[list[RunReport], int, int]:
        """Dispatch flows through Author -> Debugger with bounded concurrency."""
        queue = FlowQueue(maxsize=2 * self._config.concurrency)
        for flow in flows:
            await queue.put(flow)
        await queue.close()

        return await dispatch_parallel(
            queue,
            concurrency=self._config.concurrency,
            build_author=self._build_author,
            build_debugger=lambda: self._build_debugger(ledger),
            bus=self._bus,
            ledger=ledger,
            store=self._store,
            mode=job.mode,
            force_overwrite=self._config.force_overwrite,
            force_rerun=job.force_rerun,
            on_soft_overrun=self._config.on_soft_overrun,
            is_cancelled=lambda: self._cancelled,
            set_cancelled=self.cancel,
        )
```

**Delete** these now-dead methods (they have equivalents in parallel.py):
- `_emit_flow_cancelled`
- `_emit_budget_warning`
- `_emit_budget_exhausted`

- [ ] **Step 4: Run ALL coordinator tests to verify nothing broke**

Run: `pytest tests/test_coordinator_session.py -v`
Expected: all PASSED (existing tests use concurrency=1 which still works with parallel dispatch)

- [ ] **Step 5: Run the new concurrency test**

Run: `pytest tests/test_coordinator_session.py::TestRunJobConcurrency -v`
Expected: PASSED

- [ ] **Step 6: Run linter to verify no unused imports**

Run: `ruff check e2e_agent/coordinator/session.py`
Expected: clean

- [ ] **Step 7: Commit**

```bash
git add e2e_agent/coordinator/session.py tests/test_coordinator_session.py
git commit -m "feat(p2-m3): wire parallel dispatch into CoordinatorSession"
```

---

### Task 12: CoordinatorSession -- repair mode with parallel dispatch

**Files:**
- Modify: `tests/test_coordinator_session.py`

- [ ] **Step 1: Write the test**

Add to `TestRunJobConcurrency` in `tests/test_coordinator_session.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it passes**

Run: `pytest tests/test_coordinator_session.py::TestRunJobConcurrency::test_repair_mode_with_concurrency -v`
Expected: PASSED (repair mode also calls _dispatch_flows which now uses parallel dispatch)

- [ ] **Step 3: Commit**

```bash
git add tests/test_coordinator_session.py
git commit -m "test(p2-m3): add repair mode parallel dispatch test"
```

---

### Task 13: CLI -- enable concurrency from budgets config

**Files:**
- Modify: `e2e_agent/cli/run_cmd.py`
- Modify: `tests/test_cli_run.py`

- [ ] **Step 1: Write the failing test**

Add to `TestBuildCoordinatorConfig` class in `tests/test_cli_run.py`:

```python
    def test_concurrency_maps_from_budgets(self, configured_project: Path):
        cfg = load_project_config(configured_project)
        coord_cfg = build_coordinator_config(cfg, configured_project)
        assert coord_cfg.concurrency == cfg.budgets.concurrency
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cli_run.py::TestBuildCoordinatorConfig::test_concurrency_maps_from_budgets -v`
Expected: FAIL -- `assert 1 == 3` (currently hardcoded to 1)

- [ ] **Step 3: Update build_coordinator_config**

In `e2e_agent/cli/run_cmd.py`, change line 101:

```python
# Before:
        concurrency=1,
# After:
        concurrency=cfg.budgets.concurrency,
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_cli_run.py -k "test_concurrency_maps_from_budgets" -v`
Expected: PASSED

- [ ] **Step 5: Fix existing test assertion**

In `tests/test_cli_run.py`, `TestBuildCoordinatorConfig::test_maps_project_config_fields` asserts `coord_cfg.concurrency == 1`. Update to:

```python
        assert coord_cfg.concurrency == cfg.budgets.concurrency
```

- [ ] **Step 6: Run all CLI tests to check for regressions**

Run: `pytest tests/test_cli_run.py -v`
Expected: all PASSED

- [ ] **Step 7: Commit**

```bash
git add e2e_agent/cli/run_cmd.py tests/test_cli_run.py
git commit -m "feat(p2-m3): wire concurrency from budgets config (removes P1 hardcoded 1)"
```

---

### Task 14: Package exports + final verification

**Files:**
- Modify: `e2e_agent/coordinator/__init__.py`

- [ ] **Step 1: Update coordinator __init__.py exports**

Add imports and exports for the new modules:

```python
from e2e_agent.coordinator.parallel import dispatch_parallel
from e2e_agent.coordinator.queue import FlowQueue
```

Add to `__all__`:
```python
    "FlowQueue",
    "dispatch_parallel",
```

- [ ] **Step 2: Run full test suite**

Run: `pytest -q`
Expected: all PASSED

- [ ] **Step 3: Run linter**

Run: `ruff check . && ruff format --check .`
Expected: clean (no errors)

- [ ] **Step 4: Commit**

```bash
git add e2e_agent/coordinator/__init__.py
git commit -m "feat(p2-m3): export FlowQueue and dispatch_parallel from coordinator package"
```
