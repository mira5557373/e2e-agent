"""CandidateFlow to FlowSpec conversion (spec section 4.3, 5.1)."""

from __future__ import annotations

from ulid import ULID

from e2e_agent.explorer.types import CandidateFlow
from e2e_agent.types import SCHEMA_VERSION, FlowSpec

_TOKEN_ESTIMATES: dict[str, int] = {"p0": 5000, "p1": 3000, "p2": 1500}


def candidate_to_flowspec(
    candidate: CandidateFlow,
    base_url: str,
    *,
    flow_id: str | None = None,
) -> FlowSpec:
    """Convert a CandidateFlow to a FlowSpec with ULID ID and absolute start_url."""
    if flow_id is None:
        flow_id = str(ULID())
    start_url = base_url.rstrip("/") + candidate.route
    return FlowSpec(
        id=flow_id,
        title=candidate.title,
        start_url=start_url,
        role=candidate.role,
        priority=candidate.priority,
        prerequisites=candidate.prerequisites,
        required_data=candidate.required_data,
        required_fixtures=candidate.required_fixtures,
        must_assert=candidate.must_assert,
        related_routes=candidate.related_routes,
        related_files=candidate.related_files,
        estimated_tokens=_TOKEN_ESTIMATES.get(candidate.priority, 2000),
        tags=candidate.tags,
        human_hints=candidate.human_hints,
        version=SCHEMA_VERSION,
    )
