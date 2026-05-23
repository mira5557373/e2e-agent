"""Skill chat digest: event visibility and formatting per spec §8.7.

The skill shows a narrower set of events than the CLI's SURFACE_TYPES
(cli/output.py). This module defines the skill-specific visibility
filter and chat-optimized formatting.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import TYPE_CHECKING

from e2e_agent.events import (
    A11yReport,
    BudgetWarning,
    ChoiceRequested,
    ChoiceResolved,
    ConfirmationRequired,
    Event,
    FailureClassified,
    FlowAbandoned,
    FlowCompleted,
    FlowDiscovered,
    JobCompleted,
    TestRunCompleted,
    VisualRegression,
)

if TYPE_CHECKING:
    from e2e_agent.coordinator.types import JobResult

CHAT_VISIBLE_TYPES: tuple[type[Event], ...] = (
    FlowDiscovered,
    FlowCompleted,
    FlowAbandoned,
    TestRunCompleted,
    FailureClassified,
    BudgetWarning,
    ConfirmationRequired,
    ChoiceRequested,
    ChoiceResolved,
    JobCompleted,
    A11yReport,
    VisualRegression,
)


def is_chat_visible(event: Event) -> bool:
    """Return True if the event should be surfaced in skill chat per §8.7."""
    return isinstance(event, CHAT_VISIBLE_TYPES)


def format_for_chat(event: Event) -> str | None:
    """Format a visible event as a single chat line. Returns None for non-visible events."""
    match event:
        case FlowDiscovered(title=title, priority=pri):
            return f"Discovered flow: {title} [{pri}]"
        case FlowCompleted(status=st, iterations=it, duration_ms=ms):
            return f"Flow {st}: {it} iterations, {ms}ms"
        case FlowAbandoned(reason=reason):
            return f"Flow abandoned: {reason}"
        case TestRunCompleted(status=st, duration_ms=ms):
            return f"Test {st} ({ms}ms)"
        case FailureClassified(top_kind=kind):
            return f"Failure: {kind}"
        case BudgetWarning(tokens_used=used, tokens_limit=limit):
            pct = (used / limit * 100) if limit > 0 else 0
            return f"Budget warning: {pct:.0f}% tokens used ({used}/{limit})"
        case ConfirmationRequired(prompt=prompt):
            return f"Confirmation needed: {prompt}"
        case ChoiceRequested(prompt=prompt):
            return f"Choice needed: {prompt}"
        case ChoiceResolved(selected=sel, resolved_by=by):
            return f"Choice: {sel} (resolved by {by})"
        case JobCompleted(status=st, result_count=n, total_usd=usd):
            return f"Job {st}: {n} results (${usd:.2f})"
        case A11yReport(violations=v, critical=c):
            return f"A11y: {v} violations ({c} critical)"
        case VisualRegression(new=n, changed=ch):
            return f"Visual: {n} new baselines, {ch} changed"
        case _:
            return None


def format_confirmation_prompt(event: ConfirmationRequired) -> str:
    """Format a ConfirmationRequired event as an interactive prompt for the user."""
    lines = [event.prompt, ""]
    for i, opt in enumerate(event.options, 1):
        marker = " (default)" if opt == event.default else ""
        lines.append(f"  {i}. {opt}{marker}")
    return "\n".join(lines)


def format_choice_prompt(event: ChoiceRequested) -> str:
    """Format a ChoiceRequested event as an interactive prompt for the user."""
    lines = [event.prompt, ""]
    for i, opt in enumerate(event.options, 1):
        marker = " (default)" if opt == event.default else ""
        lines.append(f"  {i}. {opt}{marker}")
    if event.timeout_ms > 0:
        lines.append(f"\n  Timeout: {event.timeout_ms // 1000}s (default: {event.default})")
    return "\n".join(lines)


_STATUS_LABELS: dict[str, str] = {
    "green": "PASS",
    "flaky": "FLAKY",
    "red": "FAIL",
    "abandoned": "SKIP",
}


def _format_duration(ms: int) -> str:
    s = ms // 1000
    if s < 60:
        return f"{s}s"
    m, s = divmod(s, 60)
    return f"{m}m {s}s"


def format_skill_report(result: JobResult) -> str:
    """Format a JobResult as a markdown report for skill chat."""
    lines = [
        "## E2E Agent Report",
        "",
        f"**Status:** {result.status}",
        (
            f"**Flows:** {result.flows_discovered} discovered, "
            f"{result.flows_completed} completed, "
            f"{result.flows_abandoned} abandoned"
        ),
    ]
    if result.results:
        lines.append("")
        for r in result.results:
            label = _STATUS_LABELS.get(r.status, "?")
            path_part = f" → `{r.final_path}`" if r.final_path else ""
            fail_part = ""
            if r.failure and r.failure.classes:
                fail_part = f" ({r.failure.classes[0].kind.value})"
            lines.append(f"- [{label}] {r.flow_id}{fail_part}{path_part}")
    total_usd = sum(result.budget.usd.values()) if result.budget.usd else 0.0
    lines.append("")
    parts = []
    if total_usd > 0:
        parts.append(f"**Cost:** ${total_usd:.2f}")
    parts.append(f"**Duration:** {_format_duration(result.duration_ms)}")
    lines.append(" | ".join(parts))
    return "\n".join(lines)


def digest_events(events: Iterable[Event]) -> Iterator[str]:
    """Yield formatted chat lines for visible events in sequence."""
    for event in events:
        line = format_for_chat(event)
        if line is not None:
            yield line
