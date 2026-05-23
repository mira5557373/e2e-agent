"""Parallel flow dispatch via Semaphore + TaskGroup (spec section 4.2)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any, Literal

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
    FlowAbandoned,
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
    choice_manager: Any | None = None,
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
                    if on_soft_overrun == "continue_with_topup" and choice_manager is not None:
                        response = await choice_manager.request_choice(
                            prompt="Soft budget cap reached. Continue with additional budget?",
                            options=["stop", "continue"],
                            default="stop",
                            timeout_s=30.0,
                            context="budget_overrun",
                        )
                        if response.selected == "stop":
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
                    elif on_soft_overrun == "continue_with_topup" and choice_manager is not None:
                        response = await choice_manager.request_choice(
                            prompt="Soft budget cap reached. Continue with additional budget?",
                            options=["stop", "continue"],
                            default="stop",
                            timeout_s=30.0,
                            context="budget_overrun",
                        )
                        if response.selected == "stop":
                            _emit_budget_exhausted(bus, ledger)
                            set_cancelled()
                        else:
                            _emit_budget_warning(bus, ledger)
                    else:
                        _emit_budget_warning(bus, ledger)
        except Exception:
            _emit_flow_abandoned(bus, flow, "internal_error")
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


def _emit_flow_abandoned(bus: EventBus, flow: FlowSpec, reason: str) -> None:
    bus.emit(
        FlowAbandoned(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=flow.id,
            subagent="coordinator",
            timestamp=0.0,
            level="error",
            reason=reason,
        )
    )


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
