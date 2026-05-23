"""Tests for parallel flow dispatch via Semaphore + TaskGroup."""

from __future__ import annotations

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
