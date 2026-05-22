"""Explorer stopping criteria (spec section 5.1)."""

from __future__ import annotations

from e2e_agent.explorer.types import StoppingResult


def check_stopping(
    total_routes: int,
    routes_explored: int,
    flows_discovered: int,
    budget_remaining_pct: float,
    *,
    route_coverage_pct: float = 0.6,
    max_flows: int = 20,
) -> StoppingResult:
    """Check whether the Explorer should stop.

    Checks in order: budget exhausted, max flows reached, route coverage reached.
    """
    pct = routes_explored / total_routes if total_routes > 0 else 1.0
    if budget_remaining_pct <= 0:
        return StoppingResult(
            should_stop=True,
            reason="budget_exhausted",
            routes_explored_pct=pct,
            flows_discovered=flows_discovered,
            budget_remaining_pct=budget_remaining_pct,
        )
    if flows_discovered >= max_flows:
        return StoppingResult(
            should_stop=True,
            reason="max_flows_reached",
            routes_explored_pct=pct,
            flows_discovered=flows_discovered,
            budget_remaining_pct=budget_remaining_pct,
        )
    if pct >= route_coverage_pct:
        return StoppingResult(
            should_stop=True,
            reason="route_coverage_reached",
            routes_explored_pct=pct,
            flows_discovered=flows_discovered,
            budget_remaining_pct=budget_remaining_pct,
        )
    return StoppingResult(
        should_stop=False,
        reason="",
        routes_explored_pct=pct,
        flows_discovered=flows_discovered,
        budget_remaining_pct=budget_remaining_pct,
    )
