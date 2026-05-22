"""Tests for Explorer stopping criteria (spec section 5.1)."""

from e2e_agent.explorer.stopping import check_stopping


def test_continue_when_under_all_thresholds():
    result = check_stopping(
        total_routes=20,
        routes_explored=5,
        flows_discovered=3,
        budget_remaining_pct=0.8,
    )
    assert result.should_stop is False
    assert result.reason == ""
    assert result.routes_explored_pct == 0.25
    assert result.flows_discovered == 3


def test_stop_on_route_coverage():
    result = check_stopping(
        total_routes=10,
        routes_explored=6,
        flows_discovered=5,
        budget_remaining_pct=0.5,
    )
    assert result.should_stop is True
    assert result.reason == "route_coverage_reached"
    assert result.routes_explored_pct == 0.6


def test_stop_on_max_flows():
    result = check_stopping(
        total_routes=100,
        routes_explored=10,
        flows_discovered=20,
        budget_remaining_pct=0.5,
    )
    assert result.should_stop is True
    assert result.reason == "max_flows_reached"


def test_stop_on_budget_exhausted():
    result = check_stopping(
        total_routes=100,
        routes_explored=10,
        flows_discovered=5,
        budget_remaining_pct=0.0,
    )
    assert result.should_stop is True
    assert result.reason == "budget_exhausted"


def test_budget_takes_priority_over_other_criteria():
    result = check_stopping(
        total_routes=10,
        routes_explored=10,
        flows_discovered=30,
        budget_remaining_pct=0.0,
    )
    assert result.reason == "budget_exhausted"


def test_max_flows_before_route_coverage():
    result = check_stopping(
        total_routes=10,
        routes_explored=8,
        flows_discovered=20,
        budget_remaining_pct=0.5,
    )
    assert result.reason == "max_flows_reached"


def test_custom_thresholds():
    result = check_stopping(
        total_routes=10,
        routes_explored=8,
        flows_discovered=5,
        budget_remaining_pct=0.5,
        route_coverage_pct=0.9,
        max_flows=50,
    )
    assert result.should_stop is False


def test_custom_thresholds_trigger():
    result = check_stopping(
        total_routes=10,
        routes_explored=5,
        flows_discovered=5,
        budget_remaining_pct=0.5,
        route_coverage_pct=0.5,
        max_flows=5,
    )
    assert result.should_stop is True


def test_zero_routes_treated_as_full_coverage():
    result = check_stopping(
        total_routes=0,
        routes_explored=0,
        flows_discovered=0,
        budget_remaining_pct=0.8,
    )
    assert result.should_stop is True
    assert result.reason == "route_coverage_reached"
    assert result.routes_explored_pct == 1.0


def test_exact_threshold_triggers():
    result = check_stopping(
        total_routes=10,
        routes_explored=6,
        flows_discovered=5,
        budget_remaining_pct=0.5,
        route_coverage_pct=0.6,
    )
    assert result.should_stop is True
    assert result.reason == "route_coverage_reached"
