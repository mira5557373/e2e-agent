"""Tests for coordinator dimension config and wiring."""

from e2e_agent.coordinator.types import CoordinatorConfig

# --- CoordinatorConfig dimension fields ---


def test_coordinator_config_dimensions_default_off():
    cfg = CoordinatorConfig(project_root=".", test_dir="tests", base_url="http://localhost:3000")
    assert cfg.visual_regression is False
    assert cfg.a11y is False


def test_coordinator_config_dimensions_enabled():
    cfg = CoordinatorConfig(
        project_root=".",
        test_dir="tests",
        base_url="http://localhost:3000",
        visual_regression=True,
        a11y=True,
    )
    assert cfg.visual_regression is True
    assert cfg.a11y is True


# --- _build_author passes dimensions ---


def _make_config(**overrides) -> CoordinatorConfig:
    defaults = dict(
        project_root="/tmp/proj",
        test_dir="tests",
        base_url="http://localhost:3000",
    )
    defaults.update(overrides)
    return CoordinatorConfig(**defaults)


def test_build_author_passes_a11y():
    from e2e_agent.coordinator.session import CoordinatorSession
    from e2e_agent.events import EventBus

    cfg = _make_config(a11y=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    author = session._build_author()
    assert author._config.a11y is True


def test_build_author_passes_visual_regression():
    from e2e_agent.coordinator.session import CoordinatorSession
    from e2e_agent.events import EventBus

    cfg = _make_config(visual_regression=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    author = session._build_author()
    assert author._config.visual_regression is True


def test_build_author_dimensions_off_by_default():
    from e2e_agent.coordinator.session import CoordinatorSession
    from e2e_agent.events import EventBus

    cfg = _make_config()
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    author = session._build_author()
    assert author._config.a11y is False
    assert author._config.visual_regression is False


# --- _build_debugger passes dimensions ---


def test_build_debugger_passes_a11y():
    from e2e_agent.coordinator.budgets import BudgetLedger
    from e2e_agent.coordinator.session import CoordinatorSession
    from e2e_agent.events import EventBus
    from e2e_agent.types import BudgetConfig

    cfg = _make_config(a11y=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    ledger = BudgetLedger(BudgetConfig())
    debugger = session._build_debugger(ledger)
    assert debugger._config.a11y is True


def test_build_debugger_passes_visual_regression():
    from e2e_agent.coordinator.budgets import BudgetLedger
    from e2e_agent.coordinator.session import CoordinatorSession
    from e2e_agent.events import EventBus
    from e2e_agent.types import BudgetConfig

    cfg = _make_config(visual_regression=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    ledger = BudgetLedger(BudgetConfig())
    debugger = session._build_debugger(ledger)
    assert debugger._config.visual_regression is True


# --- RunReport audit artifacts ---


def test_run_artifacts_a11y_report_url_default():
    from e2e_agent.types import RunArtifacts

    a = RunArtifacts(
        trace_zip_url=None,
        video_url=None,
        html_report_url=None,
        screenshots=[],
        har_url=None,
        raw_logs_url=None,
    )
    assert a.a11y_report_url is None
    assert a.visual_diffs_url is None


def test_build_run_report_includes_audit_summary():
    from e2e_agent.audit.types import A11yResult, A11yViolation, AuditSummary, VisualResult
    from e2e_agent.coordinator.results import build_run_report
    from e2e_agent.debugger.types import DebuggerResult
    from e2e_agent.types import BudgetUsage, FlowSpec

    flow = FlowSpec(
        id="flow-1",
        title="Login",
        start_url="http://localhost:3000/login",
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=["page loads"],
        related_routes=["/login"],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )
    audit = AuditSummary(
        a11y=A11yResult(violations=[A11yViolation(rule_id="r", impact="minor", description="d")]),
        visual=VisualResult(),
    )
    debugger_result = DebuggerResult(
        ok=True,
        status="green",
        iterations=1,
        flake_runs_passed=3,
        final_path="tests/login.spec.ts",
        final_content="content",
        audit_results=audit,
    )
    budget = BudgetUsage(tokens={}, usd={}, wall_seconds=0.0, iterations=0)
    report = build_run_report(flow, debugger_result, budget)
    assert report.audit_summary is not None
    assert report.audit_summary.a11y is not None


def test_build_run_report_no_audit_when_none():
    from e2e_agent.coordinator.results import build_run_report
    from e2e_agent.debugger.types import DebuggerResult
    from e2e_agent.types import BudgetUsage, FlowSpec

    flow = FlowSpec(
        id="flow-1",
        title="Login",
        start_url="http://localhost:3000/login",
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=["page loads"],
        related_routes=["/login"],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )
    debugger_result = DebuggerResult(
        ok=True,
        status="green",
        iterations=1,
        flake_runs_passed=3,
        final_path="tests/login.spec.ts",
        final_content="content",
    )
    budget = BudgetUsage(tokens={}, usd={}, wall_seconds=0.0, iterations=0)
    report = build_run_report(flow, debugger_result, budget)
    assert report.audit_summary is None
