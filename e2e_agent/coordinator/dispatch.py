"""Per-flow dispatch: Author -> Debugger pipeline (spec section 4.2)."""

from __future__ import annotations

from typing import Literal

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import RepairContext
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.results import build_run_report
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.enums import FailureKind
from e2e_agent.events import EventBus, FlowAbandoned, FlowCompleted, FlowStarted
from e2e_agent.types import ClassifiedFailure, FlowSpec, RunReport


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
    existing_content: str | None = None,
) -> tuple[RunReport | None, Literal["completed", "abandoned"]]:
    """Run a single flow through the Author -> Debugger pipeline.

    Returns (report, outcome) where outcome is "completed" if a RunReport
    was produced, or "abandoned" if the flow could not proceed.
    """
    _emit_flow_started(bus, flow, mode)

    repair_ctx: RepairContext | None = None
    if mode == "repair" and existing_content is not None:
        repair_ctx = _build_repair_context(existing_content)

    author_mode: Literal["new", "repair"] = "repair" if mode == "repair" else "new"
    author_result = await author.author_flow(
        flow,
        mode=author_mode,
        repair_ctx=repair_ctx,
        force_overwrite=force_overwrite,
    )

    retries = 0
    while (
        not author_result.ok
        and author_result.error == "compile_error"
        and retries < max_compile_retries
    ):
        retries += 1
        author_result = await author.author_flow(
            flow,
            mode=author_mode,
            repair_ctx=repair_ctx,
            force_overwrite=force_overwrite,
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


def _build_repair_context(existing_content: str) -> RepairContext:
    """Build a RepairContext with a placeholder classification for initial repair."""
    return RepairContext(
        existing_content=existing_content,
        failure=ClassifiedFailure(
            kind=FailureKind.UNKNOWN,
            confidence=0.0,
            rationale="initial repair: classification pending from debugger run",
            suggested_fix="none",
        ),
    )


def _emit_flow_started(bus: EventBus, flow: FlowSpec, mode: str) -> None:
    bus.emit(
        FlowStarted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=flow.id,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            flow_title=flow.title,
            priority=flow.priority,
            mode="new" if mode == "run" else mode,
        )
    )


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
            level="warn",
            reason=reason,
        )
    )


def _emit_flow_completed(bus: EventBus, flow: FlowSpec, report: RunReport) -> None:
    bus.emit(
        FlowCompleted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=flow.id,
            subagent="coordinator",
            timestamp=0.0,
            level="info" if report.status == "green" else "warn",
            status=report.status,
            iterations=report.iterations,
            duration_ms=report.duration_ms,
        )
    )
