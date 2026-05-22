"""Intent hash and dedup logic for Explorer (spec section 5.1 step 3)."""

from __future__ import annotations

import hashlib

from e2e_agent.explorer.types import CandidateFlow


def intent_hash(route: str, intent: str) -> str:
    """Compute a route+intent hash for coverage_map dedup."""
    raw = f"{route}:{intent}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def dedup_flows(
    candidates: list[CandidateFlow],
    coverage_hashes: set[str] | None = None,
) -> tuple[list[CandidateFlow], list[tuple[CandidateFlow, str]]]:
    """Dedup candidates against coverage_map and each other.

    Returns (kept, skipped) where skipped entries include the reason.
    """
    if coverage_hashes is None:
        coverage_hashes = set()
    kept: list[CandidateFlow] = []
    skipped: list[tuple[CandidateFlow, str]] = []
    seen: set[str] = set()
    for candidate in candidates:
        h = intent_hash(candidate.route, candidate.intent)
        if h in coverage_hashes:
            skipped.append((candidate, "already_covered"))
        elif h in seen:
            skipped.append((candidate, "duplicate"))
        else:
            seen.add(h)
            kept.append(candidate)
    return kept, skipped
