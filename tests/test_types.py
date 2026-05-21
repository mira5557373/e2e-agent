from dataclasses import asdict

from e2e_agent.enums import ErrorKind
from e2e_agent.types import ToolResult


def test_tool_result_ok():
    r: ToolResult[int] = ToolResult(ok=True, value=42, duration_ms=5)
    assert r.ok
    assert r.value == 42
    assert r.error is None
    assert r.error_kind is None
    assert r.warnings == []
    assert r.metadata == {}
    assert r.tool_version == 1


def test_tool_result_error():
    r: ToolResult[None] = ToolResult(
        ok=False,
        error="selector 'foo' not found",
        error_kind=ErrorKind.NOT_FOUND,
        duration_ms=120,
        correlation_id="author-001",
    )
    assert not r.ok
    assert r.value is None
    assert r.error_kind == ErrorKind.NOT_FOUND


def test_tool_result_warnings_default_isolated():
    # Default-factory list must NOT be shared between instances
    a: ToolResult[int] = ToolResult(ok=True, value=1)
    b: ToolResult[int] = ToolResult(ok=True, value=2)
    a.warnings.append("careful")
    assert b.warnings == []


def test_tool_result_serializable():
    r: ToolResult[int] = ToolResult(
        ok=False, error="x", error_kind=ErrorKind.FORBIDDEN,
        warnings=["w1"], metadata={"k": "v"},
    )
    d = asdict(r)
    assert d["error_kind"] == ErrorKind.FORBIDDEN  # asdict preserves enum
    assert d["warnings"] == ["w1"]
    assert d["metadata"] == {"k": "v"}


def test_viewport_defaults():
    from e2e_agent.types import Viewport

    vp = Viewport(name="desktop", width=1280, height=800)
    assert vp.device_scale_factor == 1.0
    assert vp.is_mobile is False


def test_budget_config_defaults_match_spec_p1():
    from e2e_agent.types import BudgetConfig

    # Spec §4.6 single-dim defaults for P1
    bc = BudgetConfig()
    assert bc.tokens_per_job == 500_000
    assert bc.wall_time_min == 30
    assert bc.iterations_per_flow == 8
    assert bc.concurrency == 3            # default for the type; P1 forces 1 at job dispatch
    assert bc.flake_runs == 3
    assert bc.per_spec_exec_timeout_s == 300
    assert bc.pricing_overrides == {}


def test_auth_role_minimal():
    from e2e_agent.types import AuthRole

    role = AuthRole(name="user", env_email="E2E_USER_EMAIL", env_password="E2E_USER_PASSWORD")
    assert role.storage_state_path is None
    assert role.login_recipe is None


def test_runner_config_defaults():
    from e2e_agent.types import RunnerConfig

    rc = RunnerConfig()
    assert rc.mode == "managed"
    assert rc.workers == 1
    assert rc.headed is False
    assert rc.base_branch is None
