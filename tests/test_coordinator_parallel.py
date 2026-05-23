"""Tests for parallel flow dispatch via Semaphore + TaskGroup."""

from __future__ import annotations

import asyncio

import pytest

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import AuthorConfig, ValidationResult
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.parallel import dispatch_parallel
from e2e_agent.coordinator.queue import FlowQueue
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.events import EventBus, FlowAbandoned, FlowCompleted, FlowStarted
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
        captured: list = []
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


class TestDispatchParallelBudget:
    @pytest.mark.asyncio
    async def test_hard_budget_cancels_remaining_flows(self, redactor):
        from e2e_agent.events import BudgetExhausted, FlowCancelled

        bus = EventBus(job_id="budget-test", redactor=redactor)
        captured: list = []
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

    @pytest.mark.asyncio
    async def test_soft_cap_stop_cancels_after_first(self, redactor):
        from e2e_agent.events import BudgetExhausted

        bus = EventBus(job_id="soft-test", redactor=redactor)
        captured: list = []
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
        captured: list = []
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


class TestDispatchParallelCancellation:
    @pytest.mark.asyncio
    async def test_pre_cancelled_skips_all_flows(self, redactor):
        from e2e_agent.events import FlowCancelled

        bus = EventBus(job_id="cancel-test", redactor=redactor)
        captured: list = []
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
        captured: list = []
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

    @pytest.mark.asyncio
    async def test_worker_error_emits_flow_abandoned(self, redactor):
        """Unhandled exceptions in a worker should emit FlowAbandoned."""
        bus = EventBus(job_id="err-event-test", redactor=redactor)
        captured: list = []
        bus.subscribe(captured.append)
        ledger = BudgetLedger(BudgetConfig())

        async def _always_fails(path: str, content: str) -> RunResult:
            raise RuntimeError("boom")

        queue = FlowQueue()
        await queue.put(_make_flow("f-err"))
        await queue.close()

        results, abandoned, cancelled = await dispatch_parallel(
            queue,
            concurrency=1,
            build_author=_author_factory(bus),
            build_debugger=_debugger_factory(bus, runner=_always_fails),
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

        assert abandoned == 1
        abandoned_events = [e for e in captured if isinstance(e, FlowAbandoned)]
        assert len(abandoned_events) >= 1
        assert any(e.reason == "internal_error" for e in abandoned_events)


class TestDispatchParallelPriority:
    @pytest.mark.asyncio
    async def test_p0_dispatched_before_p2(self, redactor):
        """With concurrency=1, flows should be dispatched in priority order."""
        bus = EventBus(job_id="prio-test", redactor=redactor)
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
        flow_ids = [r.flow_id for r in results]
        assert flow_ids == ["f-p0", "f-p1", "f-p2"]
