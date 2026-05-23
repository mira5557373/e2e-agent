"""Output formatting for CLI: JSON-lines events, human-readable events, job summaries."""

from __future__ import annotations

import dataclasses
import json
import time as _time
from typing import TYPE_CHECKING

from e2e_agent.events import (
    A11yReport,
    BudgetExhausted,
    BudgetWarning,
    ChoiceRequested,
    ChoiceResolved,
    Event,
    FailureClassified,
    FlowAbandoned,
    FlowCompleted,
    FlowDiscovered,
    FlowsPlanned,
    FlowStarted,
    IndexReady,
    JobCompleted,
    JobFailed,
    JobStarted,
    LighthouseReport,
    RepairStarted,
    TestRunCompleted,
    VisualRegression,
)

if TYPE_CHECKING:
    from e2e_agent.coordinator.types import JobResult

SURFACE_TYPES: tuple[type[Event], ...] = (
    JobStarted,
    JobCompleted,
    JobFailed,
    IndexReady,
    FlowDiscovered,
    FlowsPlanned,
    FlowStarted,
    FlowCompleted,
    FlowAbandoned,
    TestRunCompleted,
    FailureClassified,
    BudgetWarning,
    BudgetExhausted,
    RepairStarted,
    ChoiceRequested,
    ChoiceResolved,
    A11yReport,
    VisualRegression,
    LighthouseReport,
)

__all__ = [
    "SURFACE_TYPES",
    "format_event_human",
    "format_event_json",
    "format_job_summary",
    "is_surface_event",
]


def format_event_json(event: Event) -> str:
    """Serialize an Event dataclass to a single JSON line with a ``type`` field."""
    d = dataclasses.asdict(event)
    d["type"] = type(event).__name__
    return json.dumps(d, default=str, separators=(",", ":"))


def _ts(timestamp: float) -> str:
    return _time.strftime("%H:%M:%S", _time.localtime(timestamp))


def format_event_human(event: Event) -> str:
    """Format an event as a single human-readable line for CLI output."""
    ts = _ts(event.timestamp)
    match event:
        case JobStarted(mode=mode):
            return f"[{ts}] Job started (mode={mode})"
        case IndexReady(framework=fw, routes=r, components=c, endpoints=e):
            return f"[{ts}] Index ready: {fw} — {r} routes, {c} components, {e} endpoints"
        case FlowDiscovered(title=title, priority=pri):
            return f"[{ts}] Flow discovered: {title} ({pri})"
        case FlowsPlanned(total_discovered=n, total_skipped=s):
            return f"[{ts}] {n} flows planned, {s} skipped"
        case RepairStarted(spec_path=sp, target_count=n):
            return f"[{ts}] Repairing {sp} ({n} target(s))"
        case FlowStarted(flow_title=title, priority=pri):
            return f"[{ts}] Flow started: {title} ({pri})"
        case FlowCompleted(status=st, iterations=it, duration_ms=ms):
            return f"[{ts}] Flow completed: {st} ({it} iterations, {ms}ms)"
        case FlowAbandoned(reason=reason):
            return f"[{ts}] Flow abandoned: {reason}"
        case TestRunCompleted(spec_path=sp, status=st, duration_ms=ms):
            return f"[{ts}] Test run: {st} — {sp} ({ms}ms)"
        case FailureClassified(top_kind=kind, top_confidence=conf):
            return f"[{ts}] Failure classified: {kind} (confidence={conf:.0%})"
        case BudgetWarning(tokens_used=t, tokens_limit=lim):
            return f"[{ts}] Budget warning: {t}/{lim} tokens used"
        case BudgetExhausted(reason=reason):
            return f"[{ts}] Budget exhausted: {reason}"
        case JobCompleted(status=st, result_count=n, total_usd=usd):
            return f"[{ts}] Job complete: {st} ({n} results, ${usd:.2f})"
        case JobFailed(reason=reason, error=err):
            return f"[{ts}] Job failed: {reason} — {err}"
        case A11yReport(violations=v, critical=c):
            return f"[{ts}] A11y audit: {v} violations ({c} critical)"
        case VisualRegression(new=n, changed=ch):
            return f"[{ts}] Visual regression: {n} new baselines, {ch} changed"
        case LighthouseReport(summary=s):
            return f"[{ts}] Lighthouse: {s}"
        case ChoiceRequested(prompt=prompt, options=opts, default=dflt):
            opts_str = ", ".join(f"{o} (default)" if o == dflt else o for o in opts)
            return f"[{ts}] Choice needed: {prompt} [{opts_str}]"
        case ChoiceResolved(selected=sel, resolved_by=by):
            return f"[{ts}] Choice resolved: {sel} (by {by})"
        case _:
            return f"[{ts}] [{type(event).__name__}] {event.level}"


def is_surface_event(event: Event) -> bool:
    """Return True if the event type should be surfaced in CLI output."""
    return isinstance(event, SURFACE_TYPES)


def _format_duration(ms: int) -> str:
    """Format milliseconds as a human-readable duration string."""
    s = ms // 1000
    if s < 60:
        return f"{s}s"
    if s < 3600:
        m, s = divmod(s, 60)
        return f"{m}m {s}s"
    h, remainder = divmod(s, 3600)
    m, s = divmod(remainder, 60)
    return f"{h}h {m}m {s}s"


def format_job_summary(result: JobResult) -> str:
    """Format a JobResult as a multi-line human-readable summary."""
    lines = [
        "",
        f"Status:    {result.status}",
        f"Flows:     {result.flows_discovered} discovered, {result.flows_completed} completed",
    ]
    if result.flows_abandoned:
        lines.append(f"Abandoned: {result.flows_abandoned}")
    if result.flows_cancelled:
        lines.append(f"Cancelled: {result.flows_cancelled}")
    total_usd = sum(result.budget.usd.values()) if result.budget.usd else 0.0
    if total_usd > 0:
        lines.append(f"Cost:      ${total_usd:.2f}")
    lines.append(f"Duration:  {_format_duration(result.duration_ms)}")
    return "\n".join(lines)
