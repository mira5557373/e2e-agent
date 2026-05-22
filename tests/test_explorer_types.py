"""Tests for Explorer type construction and defaults."""

from e2e_agent.explorer.types import CandidateFlow, ExplorerConfig, StoppingResult


def test_explorer_config_defaults():
    cfg = ExplorerConfig(base_url="http://localhost:3000")
    assert cfg.base_url == "http://localhost:3000"
    assert cfg.prompt is None
    assert cfg.route_coverage_pct == 0.6
    assert cfg.max_flows == 20
    assert cfg.budget_tokens == 100_000
    assert cfg.auth_roles == []


def test_explorer_config_custom():
    cfg = ExplorerConfig(
        base_url="http://localhost:8080",
        prompt="test checkout and login",
        route_coverage_pct=0.8,
        max_flows=30,
        budget_tokens=200_000,
        auth_roles=["user", "admin"],
    )
    assert cfg.prompt == "test checkout and login"
    assert cfg.route_coverage_pct == 0.8
    assert cfg.max_flows == 30
    assert cfg.budget_tokens == 200_000
    assert cfg.auth_roles == ["user", "admin"]


def test_candidate_flow_minimal():
    cf = CandidateFlow(
        route="/checkout",
        title="Checkout flow",
        intent="checkout_navigation",
        priority="p0",
    )
    assert cf.route == "/checkout"
    assert cf.title == "Checkout flow"
    assert cf.intent == "checkout_navigation"
    assert cf.priority == "p0"
    assert cf.role is None
    assert cf.related_routes == []
    assert cf.related_files == []
    assert cf.tags == []
    assert cf.prerequisites == []
    assert cf.required_data == {}
    assert cf.required_fixtures == []
    assert cf.must_assert == []
    assert cf.human_hints == []


def test_candidate_flow_all_fields():
    cf = CandidateFlow(
        route="/login",
        title="Login authentication",
        intent="login_auth",
        priority="p0",
        role="user",
        related_routes=["/login", "/dashboard"],
        related_files=["app/login/page.tsx"],
        tags=["auth"],
        prerequisites=["account_exists"],
        required_data={"email": "test@example.com"},
        required_fixtures=["auth_state"],
        must_assert=["redirect to dashboard"],
    )
    assert cf.role == "user"
    assert cf.related_routes == ["/login", "/dashboard"]
    assert cf.tags == ["auth"]
    assert cf.prerequisites == ["account_exists"]
    assert cf.required_data == {"email": "test@example.com"}
    assert cf.must_assert == ["redirect to dashboard"]


def test_stopping_result_should_stop():
    sr = StoppingResult(
        should_stop=True,
        reason="max_flows_reached",
        routes_explored_pct=0.45,
        flows_discovered=20,
        budget_remaining_pct=0.5,
    )
    assert sr.should_stop is True
    assert sr.reason == "max_flows_reached"
    assert sr.routes_explored_pct == 0.45
    assert sr.flows_discovered == 20
    assert sr.budget_remaining_pct == 0.5


def test_stopping_result_should_continue():
    sr = StoppingResult(
        should_stop=False,
        reason="",
        routes_explored_pct=0.3,
        flows_discovered=5,
        budget_remaining_pct=0.8,
    )
    assert sr.should_stop is False
    assert sr.reason == ""
