"""Progress tracker: infinite loop and progression detection (spec section 4.4).

infinite_loop: same failure class persists 3+ consecutive iterations with no progress.
"""

from __future__ import annotations

from e2e_agent.debugger.types import IterationRecord
from e2e_agent.types import ClassifiedFailure


def is_infinite_loop(
    history: list[IterationRecord],
    *,
    threshold: int = 3,
) -> bool:
    """Detect if the same failure class persists without progress.

    Checks the last `threshold` iterations. If all have the same FailureKind,
    returns True (the loop is stuck).
    """
    if len(history) < threshold:
        return False
    tail = history[-threshold:]
    kinds = [r.classification.kind for r in tail if r.classification is not None]
    if len(kinds) < threshold:
        return False
    return len(set(kinds)) == 1


def has_progressed(
    previous: ClassifiedFailure | None,
    current: ClassifiedFailure | None,
) -> bool:
    """Check if there's been progress between two classifications.

    Progress = different failure kind or either classification is None (passed).
    """
    if previous is None or current is None:
        return True
    return previous.kind != current.kind
