# P1.M11 RunContext Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the `RunContext` runtime object that threads config, budgets, store, bus, policies, and cancellation through the Coordinator and subagents (spec §4.3), including the `CheckpointWriter` protocol and `ConfirmationRequired` event.

**Architecture:** Three new/modified files: `e2e_agent/checkpoint.py` (CheckpointWriter protocol + NullCheckpointWriter), `e2e_agent/run_context.py` (RunContext dataclass + factory function), and additions to `e2e_agent/events.py` (ConfirmationRequired event). RunContext lives in its own module (not types.py) to avoid circular imports with coordinator/budgets.py. It uses BudgetLedger as the mutable usage ledger, ProjectConfig as the config type, and delegates event emission through the EventBus.

**Tech Stack:** Python 3.11+, dataclasses, typing.Protocol, existing e2e_agent modules (types, events, policies, config, coordinator.budgets, coordinator.types, knowledge.store, checkpoint).

---

## File Structure

```
e2e_agent/
  checkpoint.py       -- CREATE: CheckpointWriter protocol + NullCheckpointWriter
  run_context.py      -- CREATE: RunContext dataclass + build_run_context factory

  events.py           -- MODIFY: add ConfirmationRequired event subclass

tests/
  test_checkpoint.py  -- CREATE: protocol conformance + NullCheckpointWriter behavior
  test_run_context.py -- CREATE: construction, cancellation, overrun, build_result, factory

  conftest.py         -- MODIFY: add project_config + run_context fixtures
```

---

### Import management

> **Important for implementers:** `tests/test_run_context.py` is built incrementally across Tasks 1–11. Task 1 creates the file with minimal imports. Task 3 **replaces the entire import block** with a comprehensive set covering Tasks 3–9. Task 10 extends one import line. Never add imports inline mid-file — always update the sorted import block at the top.

---

### Task 1: ConfirmationRequired event

**Files:**
- Modify: `e2e_agent/events.py` (after BudgetExhausted, ~line 235)
- Test: `tests/test_run_context.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_run_context.py` (minimal imports — Task 3 will extend):

```python
"""Tests for RunContext, ConfirmationRequired, and related components."""

from e2e_agent.events import ConfirmationRequired, EventBus


class TestConfirmationRequired:
    def test_default_fields(self):
        evt = ConfirmationRequired(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
        )
        assert evt.prompt == ""
        assert evt.options == ["stop", "continue"]
        assert evt.default == "stop"
        assert evt.timeout_ms == 30_000

    def test_custom_fields(self):
        evt = ConfirmationRequired(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            prompt="Budget exceeded. Continue?",
            options=["stop", "continue", "topup"],
            default="continue",
            timeout_ms=60_000,
        )
        assert evt.prompt == "Budget exceeded. Continue?"
        assert evt.options == ["stop", "continue", "topup"]
        assert evt.default == "continue"
        assert evt.timeout_ms == 60_000

    def test_emitted_through_bus(self, bus: EventBus):
        captured = []
        bus.subscribe(lambda e: captured.append(e))

        bus.emit(
            ConfirmationRequired(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="warn",
                prompt="Continue?",
            )
        )

        assert len(captured) == 1
        assert isinstance(captured[0], ConfirmationRequired)
        assert captured[0].prompt == "Continue?"
        assert captured[0].job_id == "job_test"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_run_context.py::TestConfirmationRequired -v`
Expected: FAIL with `ImportError: cannot import name 'ConfirmationRequired'`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/events.py` after the `BudgetExhausted` class (after line 235):

```python
@dataclass
class ConfirmationRequired(Event):
    """Emitted when soft budget cap reached and interactive confirmation needed (spec §4.2)."""

    prompt: str = ""
    options: list[str] = field(default_factory=lambda: ["stop", "continue"])
    default: str = "stop"
    timeout_ms: int = 30_000
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_run_context.py::TestConfirmationRequired -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/events.py tests/test_run_context.py
git commit -m "feat: add ConfirmationRequired event (spec §4.2, §7.2)"
```

---

### Task 2: CheckpointWriter protocol

**Files:**
- Create: `e2e_agent/checkpoint.py`
- Create: `tests/test_checkpoint.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_checkpoint.py`:

```python
"""Tests for CheckpointWriter protocol and NullCheckpointWriter."""

import pytest

from e2e_agent.checkpoint import CheckpointWriter, NullCheckpointWriter


class TestCheckpointWriterProtocol:
    def test_protocol_is_runtime_checkable(self):
        assert isinstance(NullCheckpointWriter(), CheckpointWriter)

    def test_non_conforming_object_fails(self):
        assert not isinstance(object(), CheckpointWriter)


class TestNullCheckpointWriter:
    @pytest.mark.asyncio
    async def test_save_succeeds_silently(self):
        writer = NullCheckpointWriter()
        await writer.save("job-1", {"step": 3, "flows": ["a", "b"]})

    @pytest.mark.asyncio
    async def test_load_returns_none(self):
        writer = NullCheckpointWriter()
        result = await writer.load("job-1")
        assert result is None

    @pytest.mark.asyncio
    async def test_clear_succeeds_silently(self):
        writer = NullCheckpointWriter()
        await writer.clear("job-1")

    @pytest.mark.asyncio
    async def test_round_trip_returns_none(self):
        writer = NullCheckpointWriter()
        await writer.save("job-1", {"step": 5})
        result = await writer.load("job-1")
        assert result is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_checkpoint.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.checkpoint'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/checkpoint.py`:

```python
"""CheckpointWriter protocol and NullCheckpointWriter (spec §4.2)."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class CheckpointWriter(Protocol):
    """Protocol for resumable job state persistence."""

    async def save(self, job_id: str, state: dict[str, Any]) -> None: ...

    async def load(self, job_id: str) -> dict[str, Any] | None: ...

    async def clear(self, job_id: str) -> None: ...


class NullCheckpointWriter:
    """No-op checkpoint writer for non-resumable runs (P1 default)."""

    async def save(self, job_id: str, state: dict[str, Any]) -> None:
        pass

    async def load(self, job_id: str) -> dict[str, Any] | None:
        return None

    async def clear(self, job_id: str) -> None:
        pass
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_checkpoint.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/checkpoint.py tests/test_checkpoint.py
git commit -m "feat: add CheckpointWriter protocol and NullCheckpointWriter"
```

---

### Task 3: RunContext dataclass — fields and construction

**Files:**
- Create: `e2e_agent/run_context.py`
- Modify: `tests/test_run_context.py`

- [ ] **Step 1: Write the failing tests**

**Replace** the import block at the top of `tests/test_run_context.py` with this comprehensive set (covers Tasks 3–9). Then append the helpers and test class below.

New import block (replaces lines 1–3):

```python
"""Tests for RunContext, ConfirmationRequired, and related components."""

from pathlib import Path

import pytest

from e2e_agent.checkpoint import NullCheckpointWriter
from e2e_agent.config import ProjectConfig, default_config_dict
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.types import JobResult
from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    ConfirmationRequired,
    EventBus,
)
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import NetworkPolicy, PathPolicy
from e2e_agent.run_context import RunContext
from e2e_agent.types import (
    BudgetConfig,
    BudgetUsage,
    JobSpec,
    RunArtifacts,
    RunReport,
)
```

Append helpers and test class after `TestConfirmationRequired`:

```python
def _make_job(job_id: str = "test-job-001") -> JobSpec:
    return JobSpec(
        job_id=job_id,
        mode="run",
        prompt=None,
        scope=[],
        target_paths=[],
    )


def _make_config(project_root: Path) -> ProjectConfig:
    data = default_config_dict()
    data["project_root"] = str(project_root)
    return ProjectConfig.model_validate(data)


def _make_ctx(
    tmp_project: Path,
    bus: EventBus,
    knowledge_store: KnowledgeStore,
    path_policy: PathPolicy,
    network_policy: NetworkPolicy,
    *,
    on_soft_overrun: str = "stop",
    force_rerun: bool = False,
) -> RunContext:
    config = _make_config(tmp_project)
    job = _make_job()
    return RunContext(
        job_id=job.job_id,
        job=job,
        config=config,
        store=knowledge_store,
        bus=bus,
        budgets=BudgetLedger(BudgetConfig()),
        concurrency=1,
        force_rerun=force_rerun,
        checkpoint=NullCheckpointWriter(),
        path_policy=path_policy,
        network_policy=network_policy,
        on_soft_overrun=on_soft_overrun,
    )


class TestRunContextConstruction:
    def test_required_fields(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        assert ctx.job_id == "test-job-001"
        assert ctx.job.mode == "run"
        assert isinstance(ctx.config, ProjectConfig)
        assert isinstance(ctx.budgets, BudgetLedger)
        assert ctx.concurrency == 1
        assert ctx.force_rerun is False
        assert isinstance(ctx.checkpoint, NullCheckpointWriter)
        assert ctx.on_soft_overrun == "stop"

    def test_default_mutable_state(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        assert ctx.cancelled is False
        assert ctx.results == []

    def test_results_list_is_independent(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx1 = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx2 = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx1.results.append(None)  # type: ignore[arg-type]
        assert ctx2.results == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_run_context.py::TestRunContextConstruction -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.run_context'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/run_context.py`:

```python
"""RunContext: runtime object threading config through the Coordinator (spec §4.3)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Literal

from e2e_agent.checkpoint import CheckpointWriter
from e2e_agent.config import ProjectConfig
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.events import EventBus
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import NetworkPolicy, PathPolicy
from e2e_agent.types import JobSpec, RunReport


@dataclass
class RunContext:
    """Runtime context threading config, budgets, store, bus, policies through Coordinator and subagents."""

    job_id: str
    job: JobSpec
    config: ProjectConfig
    store: KnowledgeStore
    bus: EventBus
    budgets: BudgetLedger
    concurrency: int
    force_rerun: bool
    checkpoint: CheckpointWriter
    path_policy: PathPolicy
    network_policy: NetworkPolicy
    on_soft_overrun: Literal["stop", "continue_with_topup", "continue_unbounded"]
    cancelled: bool = False
    results: list[RunReport] = field(default_factory=list)
    _start_time: float = field(default_factory=time.monotonic, repr=False, compare=False)
    _flows_discovered: int = field(default=0, repr=False, compare=False)
    _flows_cancelled: int = field(default=0, repr=False, compare=False)
    _flows_abandoned: int = field(default=0, repr=False, compare=False)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_run_context.py::TestRunContextConstruction -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/run_context.py tests/test_run_context.py
git commit -m "feat: add RunContext dataclass with spec §4.3 fields"
```

---

### Task 4: RunContext.request_cancel and record helpers

**Files:**
- Modify: `e2e_agent/run_context.py`
- Modify: `tests/test_run_context.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_run_context.py`:

```python
class TestRunContextCancellation:
    def test_request_cancel_sets_flag(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        assert ctx.cancelled is False
        ctx.request_cancel()
        assert ctx.cancelled is True

    def test_request_cancel_idempotent(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.request_cancel()
        ctx.request_cancel()
        assert ctx.cancelled is True


class TestRunContextRecordHelpers:
    def test_record_discovered(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.record_discovered(5)
        assert ctx._flows_discovered == 5
        ctx.record_discovered(3)
        assert ctx._flows_discovered == 8

    def test_record_cancelled(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.record_cancelled()
        ctx.record_cancelled()
        assert ctx._flows_cancelled == 2

    def test_record_abandoned(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.record_abandoned()
        assert ctx._flows_abandoned == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_run_context.py::TestRunContextCancellation tests/test_run_context.py::TestRunContextRecordHelpers -v`
Expected: FAIL with `AttributeError: 'RunContext' object has no attribute 'request_cancel'`

- [ ] **Step 3: Write minimal implementation**

Add methods to the `RunContext` class in `e2e_agent/run_context.py`:

```python
    def request_cancel(self) -> None:
        """Set cancelled flag (safe for signal handlers)."""
        self.cancelled = True

    def record_discovered(self, count: int) -> None:
        """Increment the flows-discovered counter."""
        self._flows_discovered += count

    def record_cancelled(self) -> None:
        """Increment the flows-cancelled counter."""
        self._flows_cancelled += 1

    def record_abandoned(self) -> None:
        """Increment the flows-abandoned counter."""
        self._flows_abandoned += 1
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_run_context.py::TestRunContextCancellation tests/test_run_context.py::TestRunContextRecordHelpers -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/run_context.py tests/test_run_context.py
git commit -m "feat: add RunContext.request_cancel and record helpers"
```

---

### Task 5: confirm_overrun_or_stop — "stop" mode

**Files:**
- Modify: `e2e_agent/run_context.py`
- Modify: `tests/test_run_context.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_run_context.py` (imports already at top from Task 3):

```python
class TestConfirmOverrunStop:
    @pytest.mark.asyncio
    async def test_stop_cancels_context(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="stop",
        )
        await ctx.confirm_overrun_or_stop()
        assert ctx.cancelled is True

    @pytest.mark.asyncio
    async def test_stop_emits_budget_exhausted(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        captured = []
        bus.subscribe(lambda e: captured.append(e))

        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="stop",
        )
        await ctx.confirm_overrun_or_stop()

        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(exhausted) == 1
        assert exhausted[0].reason == "soft_cap"
        assert exhausted[0].tokens_limit == 500_000
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_run_context.py::TestConfirmOverrunStop -v`
Expected: FAIL with `AttributeError: 'RunContext' object has no attribute 'confirm_overrun_or_stop'`

- [ ] **Step 3: Write minimal implementation**

Add to `RunContext` in `e2e_agent/run_context.py`. First add the import at the top:

```python
from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    ConfirmationRequired,
    EventBus,
)
```

Then add the method (partial — only "stop" branch for now):

```python
    async def confirm_overrun_or_stop(self) -> None:
        """Handle soft budget overrun per spec §4.2."""
        if self.on_soft_overrun == "stop":
            self.cancelled = True
            self.bus.emit(
                BudgetExhausted(
                    event_id="",
                    seq=0,
                    parent_event_id=None,
                    job_id="",
                    flow_id=None,
                    subagent="coordinator",
                    timestamp=0.0,
                    level="error",
                    tokens_used=self.budgets.tokens_total,
                    tokens_limit=self.config.budgets.tokens_per_job,
                    wall_seconds=self.budgets.wall_seconds,
                    wall_limit_s=self.budgets.wall_limit_s,
                    reason="soft_cap",
                )
            )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_run_context.py::TestConfirmOverrunStop -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/run_context.py tests/test_run_context.py
git commit -m "feat: add confirm_overrun_or_stop stop mode"
```

---

### Task 6: confirm_overrun_or_stop — "continue_unbounded" mode

**Files:**
- Modify: `e2e_agent/run_context.py`
- Modify: `tests/test_run_context.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_run_context.py` (imports already at top from Task 3):

```python
class TestConfirmOverrunContinueUnbounded:
    @pytest.mark.asyncio
    async def test_does_not_cancel(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="continue_unbounded",
        )
        await ctx.confirm_overrun_or_stop()
        assert ctx.cancelled is False

    @pytest.mark.asyncio
    async def test_emits_budget_warning(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        captured = []
        bus.subscribe(lambda e: captured.append(e))

        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="continue_unbounded",
        )
        await ctx.confirm_overrun_or_stop()

        warnings = [e for e in captured if isinstance(e, BudgetWarning)]
        assert len(warnings) == 1
        assert warnings[0].tokens_limit == 500_000
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_run_context.py::TestConfirmOverrunContinueUnbounded -v`
Expected: FAIL (method exists from Task 5 but has no `continue_unbounded` branch — will either raise or hit wrong branch)

- [ ] **Step 3: Write minimal implementation**

Extend `confirm_overrun_or_stop` in `e2e_agent/run_context.py` by adding the `elif` branch:

```python
        elif self.on_soft_overrun == "continue_unbounded":
            self.bus.emit(
                BudgetWarning(
                    event_id="",
                    seq=0,
                    parent_event_id=None,
                    job_id="",
                    flow_id=None,
                    subagent="coordinator",
                    timestamp=0.0,
                    level="warn",
                    tokens_used=self.budgets.tokens_total,
                    tokens_limit=self.config.budgets.tokens_per_job,
                    wall_seconds=self.budgets.wall_seconds,
                    wall_limit_s=self.budgets.wall_limit_s,
                )
            )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_run_context.py::TestConfirmOverrunContinueUnbounded -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/run_context.py tests/test_run_context.py
git commit -m "feat: add confirm_overrun_or_stop continue_unbounded mode"
```

---

### Task 7: confirm_overrun_or_stop — "continue_with_topup" mode

**Files:**
- Modify: `e2e_agent/run_context.py`
- Modify: `tests/test_run_context.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_run_context.py`:

```python
class TestConfirmOverrunContinueWithTopup:
    @pytest.mark.asyncio
    async def test_emits_confirmation_required(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        captured = []
        bus.subscribe(lambda e: captured.append(e))

        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="continue_with_topup",
        )
        await ctx.confirm_overrun_or_stop()

        confirmations = [e for e in captured if isinstance(e, ConfirmationRequired)]
        assert len(confirmations) == 1
        assert "budget" in confirmations[0].prompt.lower() or "continue" in confirmations[0].prompt.lower()
        assert "stop" in confirmations[0].options
        assert "continue" in confirmations[0].options

    @pytest.mark.asyncio
    async def test_cancels_when_no_interactive_handler(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        """P1: no interactive handler, so continue_with_topup falls back to cancel."""
        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="continue_with_topup",
        )
        await ctx.confirm_overrun_or_stop()
        assert ctx.cancelled is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_run_context.py::TestConfirmOverrunContinueWithTopup -v`
Expected: FAIL (no `continue_with_topup` branch)

- [ ] **Step 3: Write minimal implementation**

Add the `else` branch to `confirm_overrun_or_stop` in `e2e_agent/run_context.py`:

```python
        else:  # continue_with_topup
            self.bus.emit(
                ConfirmationRequired(
                    event_id="",
                    seq=0,
                    parent_event_id=None,
                    job_id="",
                    flow_id=None,
                    subagent="coordinator",
                    timestamp=0.0,
                    level="warn",
                    prompt="Soft budget cap reached. Continue?",
                    options=["stop", "continue"],
                    default="stop",
                    timeout_ms=30_000,
                )
            )
            # P1: no interactive handler. P2+ will await a ConfirmationResponse
            # from the CLI skill or web service. Until then, fall back to cancel.
            self.cancelled = True
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_run_context.py::TestConfirmOverrunContinueWithTopup -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/run_context.py tests/test_run_context.py
git commit -m "feat: add confirm_overrun_or_stop continue_with_topup mode"
```

---

### Task 8: build_result — empty and success cases

**Files:**
- Modify: `e2e_agent/run_context.py`
- Modify: `tests/test_run_context.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_run_context.py` (imports already at top from Task 3):

```python
def _make_report(
    flow_id: str,
    status: str = "green",
    iterations: int = 1,
) -> RunReport:
    return RunReport(
        flow_id=flow_id,
        test_id=f"tid-{flow_id}",
        status=status,
        iterations=iterations,
        flake_runs_passed=3,
        duration_ms=1000,
        playwright_version="1.40.0",
        final_path=f"tests/{flow_id}.spec.ts",
        failure=None,
        artifacts=RunArtifacts(
            trace_zip_url=None,
            video_url=None,
            html_report_url=None,
            screenshots=[],
            har_url=None,
            raw_logs_url=None,
        ),
        cost=BudgetUsage(tokens={}, usd={}, wall_seconds=1.0, iterations=1),
        diff_vs_prior_green=None,
    )


class TestBuildResultEmpty:
    def test_empty_results_success(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        result = ctx.build_result()

        assert isinstance(result, JobResult)
        assert result.job_id == "test-job-001"
        assert result.status == "success"
        assert result.results == []
        assert result.flows_discovered == 0
        assert result.flows_completed == 0
        assert result.flows_abandoned == 0
        assert result.flows_cancelled == 0

    def test_budget_snapshot(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.budgets.record_tokens("author", 1000)
        result = ctx.build_result()

        assert isinstance(result.budget, BudgetUsage)
        assert result.budget.tokens.get("author") == 1000

    def test_duration_ms_positive(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        result = ctx.build_result()
        assert 0 <= result.duration_ms < 5000
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_run_context.py::TestBuildResultEmpty -v`
Expected: FAIL with `AttributeError: 'RunContext' object has no attribute 'build_result'`

- [ ] **Step 3: Write minimal implementation**

Add to `RunContext` in `e2e_agent/run_context.py`. First add the import:

```python
from e2e_agent.coordinator.types import JobResult
```

Then add the method:

```python
    def build_result(self) -> JobResult:
        """Snapshot self.results + self.budgets into a JobResult (spec §4.3)."""
        if not self.results and (self._flows_cancelled > 0 or self._flows_abandoned > 0):
            status: Literal["success", "partial", "failed"] = "failed"
        elif self._flows_cancelled > 0 or self._flows_abandoned > 0:
            status = "partial"
        else:
            status = "success"
        return JobResult(
            job_id=self.job_id,
            status=status,
            results=list(self.results),
            budget=self.budgets.summary(),
            flows_discovered=self._flows_discovered,
            flows_completed=len(self.results),
            flows_abandoned=self._flows_abandoned,
            flows_cancelled=self._flows_cancelled,
            duration_ms=int((time.monotonic() - self._start_time) * 1000),
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_run_context.py::TestBuildResultEmpty -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/run_context.py tests/test_run_context.py
git commit -m "feat: add RunContext.build_result for empty/success cases"
```

---

### Task 9: build_result — mixed results and status computation

**Files:**
- Modify: `tests/test_run_context.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_run_context.py`:

```python
class TestBuildResultMixed:
    def test_all_green(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.record_discovered(3)
        ctx.results.append(_make_report("flow-1", "green"))
        ctx.results.append(_make_report("flow-2", "green"))
        ctx.results.append(_make_report("flow-3", "flaky"))

        result = ctx.build_result()
        assert result.status == "success"
        assert result.flows_completed == 3
        assert result.flows_discovered == 3
        assert result.flows_abandoned == 0

    def test_some_abandoned(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.record_discovered(3)
        ctx.results.append(_make_report("flow-1", "green"))
        ctx.record_abandoned()

        result = ctx.build_result()
        assert result.status == "partial"
        assert result.flows_completed == 1
        assert result.flows_abandoned == 1

    def test_all_cancelled_no_results(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.record_discovered(2)
        ctx.record_cancelled()
        ctx.record_cancelled()

        result = ctx.build_result()
        assert result.status == "failed"
        assert result.flows_completed == 0
        assert result.flows_cancelled == 2

    def test_some_cancelled_some_complete(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.record_discovered(3)
        ctx.results.append(_make_report("flow-1", "green"))
        ctx.record_cancelled()

        result = ctx.build_result()
        assert result.status == "partial"
        assert result.flows_completed == 1
        assert result.flows_cancelled == 1

    def test_all_abandoned_no_results(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.record_discovered(2)
        ctx.record_abandoned()
        ctx.record_abandoned()

        result = ctx.build_result()
        assert result.status == "failed"
        assert result.flows_abandoned == 2
        assert result.flows_completed == 0

    def test_results_are_copied(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.results.append(_make_report("flow-1"))
        result = ctx.build_result()

        ctx.results.append(_make_report("flow-2"))
        assert len(result.results) == 1


class TestConfirmOverrunIdempotency:
    @pytest.mark.asyncio
    async def test_continue_unbounded_multiple_calls(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        """Coordinator may call at each flow boundary; verify multiple warnings emitted."""
        captured = []
        bus.subscribe(lambda e: captured.append(e))

        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="continue_unbounded",
        )
        await ctx.confirm_overrun_or_stop()
        await ctx.confirm_overrun_or_stop()

        warnings = [e for e in captured if isinstance(e, BudgetWarning)]
        assert len(warnings) == 2
        assert ctx.cancelled is False
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_run_context.py::TestBuildResultMixed tests/test_run_context.py::TestConfirmOverrunIdempotency -v`
Expected: 7 passed (implementation from Tasks 6/8 already handles these cases — these are additional coverage)

- [ ] **Step 3: Commit**

```bash
git add tests/test_run_context.py
git commit -m "test: add build_result mixed-status scenarios"
```

---

### Task 10: build_run_context factory function

**Files:**
- Modify: `e2e_agent/run_context.py`
- Modify: `tests/test_run_context.py`

- [ ] **Step 1: Write the failing test**

In `tests/test_run_context.py`, update the existing import to add `build_run_context`:

```python
from e2e_agent.run_context import RunContext, build_run_context
```

Then append the test class:

```python
class TestBuildRunContextFactory:
    def test_creates_valid_context(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        config = _make_config(tmp_project)
        job = _make_job()
        ctx = build_run_context(
            job=job,
            config=config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
        )

        assert isinstance(ctx, RunContext)
        assert ctx.job_id == job.job_id
        assert ctx.job is job
        assert ctx.config is config
        assert ctx.store is knowledge_store
        assert ctx.bus is bus
        assert ctx.path_policy is path_policy
        assert ctx.network_policy is network_policy

    def test_uses_null_checkpoint_by_default(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        config = _make_config(tmp_project)
        job = _make_job()
        ctx = build_run_context(
            job=job,
            config=config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
        )
        assert isinstance(ctx.checkpoint, NullCheckpointWriter)

    def test_derives_concurrency_from_config(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        config = _make_config(tmp_project)
        job = _make_job()
        ctx = build_run_context(
            job=job,
            config=config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
        )
        assert ctx.concurrency == config.budgets.concurrency

    def test_derives_force_rerun_from_job(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        config = _make_config(tmp_project)
        job = JobSpec(
            job_id="job-fr",
            mode="run",
            prompt=None,
            scope=[],
            target_paths=[],
            force_rerun=True,
        )
        ctx = build_run_context(
            job=job,
            config=config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
        )
        assert ctx.force_rerun is True

    def test_custom_on_soft_overrun(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        config = _make_config(tmp_project)
        job = _make_job()
        ctx = build_run_context(
            job=job,
            config=config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
            on_soft_overrun="continue_unbounded",
        )
        assert ctx.on_soft_overrun == "continue_unbounded"

    def test_factory_creates_independent_ledgers(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        config = _make_config(tmp_project)
        ctx1 = build_run_context(
            job=_make_job("j1"), config=config, store=knowledge_store,
            bus=bus, path_policy=path_policy, network_policy=network_policy,
        )
        ctx2 = build_run_context(
            job=_make_job("j2"), config=config, store=knowledge_store,
            bus=bus, path_policy=path_policy, network_policy=network_policy,
        )
        ctx1.budgets.record_tokens("author", 5000)
        assert ctx2.budgets.tokens_total == 0

    def test_custom_checkpoint(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        config = _make_config(tmp_project)
        job = _make_job()
        custom_cp = NullCheckpointWriter()
        ctx = build_run_context(
            job=job,
            config=config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
            checkpoint=custom_cp,
        )
        assert ctx.checkpoint is custom_cp
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_run_context.py::TestBuildRunContextFactory -v`
Expected: FAIL with `ImportError: cannot import name 'build_run_context'`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/run_context.py`:

```python
from e2e_agent.types import BudgetConfig


def build_run_context(
    *,
    job: JobSpec,
    config: ProjectConfig,
    store: KnowledgeStore,
    bus: EventBus,
    path_policy: PathPolicy,
    network_policy: NetworkPolicy,
    checkpoint: CheckpointWriter | None = None,
    on_soft_overrun: Literal["stop", "continue_with_topup", "continue_unbounded"] = "stop",
) -> RunContext:
    """Build a RunContext from a ProjectConfig and infrastructure deps."""
    budget_cfg = BudgetConfig(
        tokens_per_job=config.budgets.tokens_per_job,
        usd_per_job_soft=config.budgets.usd_per_job_soft,
        wall_time_min=config.budgets.wall_time_min,
        iterations_per_flow=config.budgets.iterations_per_flow,
        concurrency=config.budgets.concurrency,
        flake_runs=config.budgets.flake_runs,
        per_spec_exec_timeout_s=config.budgets.per_spec_exec_timeout_s,
        pricing_overrides=config.budgets.pricing_overrides,
    )
    return RunContext(
        job_id=job.job_id,
        job=job,
        config=config,
        store=store,
        bus=bus,
        budgets=BudgetLedger(budget_cfg),
        concurrency=config.budgets.concurrency,
        force_rerun=job.force_rerun,
        checkpoint=checkpoint or NullCheckpointWriter(),
        path_policy=path_policy,
        network_policy=network_policy,
        on_soft_overrun=on_soft_overrun,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_run_context.py::TestBuildRunContextFactory -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/run_context.py tests/test_run_context.py
git commit -m "feat: add build_run_context factory function"
```

---

### Task 11: conftest.py fixtures

**Files:**
- Modify: `tests/conftest.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_run_context.py`:

```python
class TestRunContextFixture:
    def test_fixture_provides_valid_context(self, run_context: RunContext):
        assert isinstance(run_context, RunContext)
        assert run_context.job_id
        assert run_context.cancelled is False
        assert run_context.results == []
        assert run_context.concurrency >= 1

    def test_fixture_has_working_bus(self, run_context: RunContext):
        captured = []
        run_context.bus.subscribe(lambda e: captured.append(e))
        run_context.bus.emit_raw("info", "coordinator")
        assert len(captured) == 1

    def test_fixture_has_working_store(self, run_context: RunContext):
        assert run_context.store is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_run_context.py::TestRunContextFixture -v`
Expected: FAIL with `fixture 'run_context' not found`

- [ ] **Step 3: Add fixtures to conftest.py**

Add the following imports and fixtures to `tests/conftest.py`:

Import at top:

```python
from e2e_agent.config import ProjectConfig, default_config_dict
from e2e_agent.run_context import RunContext, build_run_context
from e2e_agent.types import JobSpec
```

Add fixtures:

```python
@pytest.fixture
def project_config(tmp_project: Path) -> ProjectConfig:
    data = default_config_dict()
    data["project_root"] = str(tmp_project)
    return ProjectConfig.model_validate(data)


@pytest.fixture
def run_context(
    bus: EventBus,
    knowledge_store: KnowledgeStore,
    path_policy: PathPolicy,
    network_policy: NetworkPolicy,
    project_config: ProjectConfig,
) -> RunContext:
    job = JobSpec(
        job_id="job-fixture-001",
        mode="run",
        prompt=None,
        scope=[],
        target_paths=[],
    )
    return build_run_context(
        job=job,
        config=project_config,
        store=knowledge_store,
        bus=bus,
        path_policy=path_policy,
        network_policy=network_policy,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_run_context.py::TestRunContextFixture -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add tests/conftest.py tests/test_run_context.py
git commit -m "feat: add project_config and run_context conftest fixtures"
```

---

### Task 12: Package exports and final lint pass

**Files:**
- Modify: `e2e_agent/run_context.py` (ensure `__all__`)
- Modify: `e2e_agent/checkpoint.py` (ensure `__all__`)

- [ ] **Step 1: Add `__all__` exports**

Add to `e2e_agent/checkpoint.py` after the imports:

```python
__all__ = ["CheckpointWriter", "NullCheckpointWriter"]
```

Add to `e2e_agent/run_context.py` after the imports:

```python
__all__ = ["RunContext", "build_run_context"]
```

- [ ] **Step 2: Run full test suite**

Run: `pytest tests/test_run_context.py tests/test_checkpoint.py -v`
Expected: All tests pass (30 tests total)

- [ ] **Step 3: Run linter**

Run: `ruff check e2e_agent/checkpoint.py e2e_agent/run_context.py tests/test_checkpoint.py tests/test_run_context.py && ruff format --check e2e_agent/checkpoint.py e2e_agent/run_context.py tests/test_checkpoint.py tests/test_run_context.py`
Expected: No errors

- [ ] **Step 4: Run full project test suite**

Run: `pytest -q`
Expected: All existing tests continue to pass, plus new tests

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/checkpoint.py e2e_agent/run_context.py
git commit -m "chore: add __all__ exports for checkpoint and run_context modules"
```
