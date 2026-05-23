"""Integration tests for the full dimensions pipeline."""

from pathlib import Path

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import AuthorConfig
from e2e_agent.cli.output import format_event_human, is_surface_event
from e2e_agent.cli.run_cmd import build_coordinator_config
from e2e_agent.config import ProjectConfig
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.dispatch import run_one_flow
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.events import A11yReport, EventBus, VisualRegression
from e2e_agent.types import BudgetConfig, FlowSpec, Viewport


def _make_flow(**overrides) -> FlowSpec:
    defaults = dict(
        id="flow-1",
        title="Login test",
        start_url="http://localhost:3000/login",
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={"email": "test@example.com", "password": "secret"},
        required_fixtures=[],
        must_assert=["page loads"],
        related_routes=["/login"],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )
    defaults.update(overrides)
    return FlowSpec(**defaults)


def _make_passed_run() -> RunResult:
    return RunResult(exit_code=0, stdout="", stderr="", duration_ms=100, status="passed")


def _make_project_config(**overrides) -> ProjectConfig:
    defaults = {
        "version": 1,
        "project_root": ".",
        "test_dir": "tests",
        "base_url": "http://localhost:3000",
        "viewports": [
            {"name": "desktop", "width": 1280, "height": 800},
            {"name": "mobile", "width": 375, "height": 812, "is_mobile": True},
        ],
        "selector_strategy": "role_text_then_testid",
        "visual_regression": False,
        "a11y": False,
        "credentials_env": ".env.e2e",
        "network_policy": {"base_url": "http://localhost:3000"},
    }
    defaults.update(overrides)
    return ProjectConfig.model_validate(defaults)


# --- Author template generates dimension code ---


async def test_author_generates_a11y_test_when_enabled():
    config = AuthorConfig(
        test_dir="tests",
        base_url="http://localhost:3000",
        a11y=True,
    )
    session = AuthorSession(config=config, bus=EventBus(job_id="j1"))
    result = await session.author_flow(_make_flow())
    assert result.ok
    assert "AxeBuilder" in result.draft.content
    assert "accessibility violations" in result.draft.content


async def test_author_generates_visual_test_when_enabled():
    config = AuthorConfig(
        test_dir="tests",
        base_url="http://localhost:3000",
        visual_regression=True,
    )
    session = AuthorSession(config=config, bus=EventBus(job_id="j1"))
    result = await session.author_flow(_make_flow())
    assert result.ok
    assert "toHaveScreenshot" in result.draft.content


async def test_author_generates_viewport_parameterized_tests():
    config = AuthorConfig(
        test_dir="tests",
        base_url="http://localhost:3000",
        viewports=[
            Viewport(name="desktop", width=1280, height=800),
            Viewport(name="mobile", width=375, height=812, is_mobile=True),
        ],
    )
    session = AuthorSession(config=config, bus=EventBus(job_id="j1"))
    result = await session.author_flow(_make_flow())
    assert result.ok
    assert "VIEWPORTS" in result.draft.content
    assert "desktop" in result.draft.content
    assert "mobile" in result.draft.content


async def test_author_no_a11y_or_visual_when_disabled():
    config = AuthorConfig(
        test_dir="tests",
        base_url="http://localhost:3000",
        a11y=False,
        visual_regression=False,
    )
    session = AuthorSession(config=config, bus=EventBus(job_id="j1"))
    result = await session.author_flow(_make_flow())
    assert result.ok
    assert "AxeBuilder" not in result.draft.content
    assert "toHaveScreenshot" not in result.draft.content


# --- Full pipeline: config -> coordinator -> audit events ---


async def test_full_pipeline_with_dimensions():
    bus = EventBus(job_id="j1")
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    flow = _make_flow()
    author = AuthorSession(
        config=AuthorConfig(
            test_dir="tests",
            base_url="http://localhost:3000",
            a11y=True,
            visual_regression=True,
        ),
        bus=bus,
    )
    debugger = DebuggerSession(
        config=DebuggerConfig(
            max_iterations=8,
            flake_runs=1,
            a11y=True,
            visual_regression=True,
        ),
        bus=bus,
        runner=runner,
    )
    ledger = BudgetLedger(BudgetConfig())

    report, outcome = await run_one_flow(
        flow, author=author, debugger=debugger, bus=bus, budgets=ledger
    )

    assert outcome == "completed"
    assert report is not None
    assert report.status == "green"
    assert report.audit_summary is not None
    assert report.audit_summary.a11y is not None
    assert report.audit_summary.visual is not None

    a11y_events = [e for e in events if isinstance(e, A11yReport)]
    vis_events = [e for e in events if isinstance(e, VisualRegression)]
    assert len(a11y_events) == 1
    assert len(vis_events) == 1


async def test_full_pipeline_no_dimensions():
    bus = EventBus(job_id="j1")
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    flow = _make_flow()
    author = AuthorSession(
        config=AuthorConfig(
            test_dir="tests",
            base_url="http://localhost:3000",
        ),
        bus=bus,
    )
    debugger = DebuggerSession(
        config=DebuggerConfig(flake_runs=1),
        bus=bus,
        runner=runner,
    )
    ledger = BudgetLedger(BudgetConfig())

    report, outcome = await run_one_flow(
        flow, author=author, debugger=debugger, bus=bus, budgets=ledger
    )

    assert outcome == "completed"
    assert report is not None
    assert report.audit_summary is None
    a11y_events = [e for e in events if isinstance(e, A11yReport)]
    assert len(a11y_events) == 0


# --- Config end-to-end wiring ---


def test_config_to_coordinator_dimensions():
    cfg = _make_project_config(visual_regression=True, a11y=True)
    coord = build_coordinator_config(cfg, Path("."))
    assert coord.visual_regression is True
    assert coord.a11y is True
    assert len(coord.viewports) == 2


# --- Subpackage completeness ---


def test_audit_in_subpackage_list():
    """Ensure e2e_agent.audit has __all__ and all exports are importable."""
    import importlib

    mod = importlib.import_module("e2e_agent.audit")
    assert hasattr(mod, "__all__")
    for name in mod.__all__:
        assert hasattr(mod, name), f"e2e_agent.audit.{name} in __all__ but not importable"


# --- Audit event formatting ---


def test_all_audit_events_are_surface_events():
    e1 = A11yReport(
        event_id="ev1",
        seq=1,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
        violations=3,
        critical=1,
    )
    e2 = VisualRegression(
        event_id="ev2",
        seq=2,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="warn",
        new=1,
        changed=2,
    )
    assert is_surface_event(e1)
    assert is_surface_event(e2)
    text1 = format_event_human(e1)
    text2 = format_event_human(e2)
    assert "3 violations" in text1
    assert "2 changed" in text2
