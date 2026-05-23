"""Skill chat digest: event visibility and formatting per spec §8.7.

The skill shows a narrower set of events than the CLI's SURFACE_TYPES
(cli/output.py). This module defines the skill-specific visibility
filter and chat-optimized formatting.
"""

from __future__ import annotations

from e2e_agent.events import (
    BudgetWarning,
    ConfirmationRequired,
    Event,
    FailureClassified,
    FlowAbandoned,
    FlowCompleted,
    FlowDiscovered,
    JobCompleted,
    TestRunCompleted,
)

CHAT_VISIBLE_TYPES: tuple[type[Event], ...] = (
    FlowDiscovered,
    FlowCompleted,
    FlowAbandoned,
    TestRunCompleted,
    FailureClassified,
    BudgetWarning,
    ConfirmationRequired,
    JobCompleted,
)


def is_chat_visible(event: Event) -> bool:
    """Return True if the event should be surfaced in skill chat per §8.7."""
    return isinstance(event, CHAT_VISIBLE_TYPES)
