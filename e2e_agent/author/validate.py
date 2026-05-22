"""Pre-handoff validation loop (spec section 5.2)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from e2e_agent.author.types import ValidationResult


async def run_validation_loop(
    validate: Callable[[], Awaitable[ValidationResult]],
    *,
    max_attempts: int = 3,
) -> tuple[bool, list[ValidationResult]]:
    """Run validation up to max_attempts times.

    Returns (passed, history) where history is the list of ValidationResults
    for each attempt.
    """
    history: list[ValidationResult] = []
    for _ in range(max_attempts):
        result = await validate()
        history.append(result)
        if result.ok:
            return True, history
    return False, history
