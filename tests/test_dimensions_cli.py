"""Tests for CLI dimension config wiring."""

from pathlib import Path

from e2e_agent.cli.run_cmd import build_coordinator_config
from e2e_agent.config import ProjectConfig


def _make_project_config(**overrides) -> ProjectConfig:
    defaults = {
        "version": 1,
        "project_root": ".",
        "test_dir": "tests",
        "base_url": "http://localhost:3000",
        "viewports": [{"name": "desktop", "width": 1280, "height": 800}],
        "selector_strategy": "role_text_then_testid",
        "visual_regression": False,
        "a11y": False,
        "credentials_env": ".env.e2e",
        "network_policy": {
            "base_url": "http://localhost:3000",
        },
    }
    defaults.update(overrides)
    return ProjectConfig.model_validate(defaults)


def test_build_coordinator_config_a11y_off():
    cfg = _make_project_config()
    coord = build_coordinator_config(cfg, Path("."))
    assert coord.a11y is False
    assert coord.visual_regression is False


def test_build_coordinator_config_a11y_on():
    cfg = _make_project_config(a11y=True)
    coord = build_coordinator_config(cfg, Path("."))
    assert coord.a11y is True


def test_build_coordinator_config_visual_on():
    cfg = _make_project_config(visual_regression=True)
    coord = build_coordinator_config(cfg, Path("."))
    assert coord.visual_regression is True


def test_build_coordinator_config_both_on():
    cfg = _make_project_config(visual_regression=True, a11y=True)
    coord = build_coordinator_config(cfg, Path("."))
    assert coord.visual_regression is True
    assert coord.a11y is True


# --- Budget all-3-dims defaults ---


def test_default_config_has_dims_on():
    """Spec section 12 Phase 2: all 3 dimensions on by default."""
    from e2e_agent.config import default_config_dict

    d = default_config_dict()
    assert d["visual_regression"] is True
    assert d["a11y"] is True


def test_default_config_budget_all_dims():
    """Spec section 4.6: all-3-dims budget defaults."""
    from e2e_agent.config import default_config_dict

    d = default_config_dict()
    assert d["budgets"]["tokens_per_job"] == 800_000
    assert d["budgets"]["wall_time_min"] == 45
    assert d["budgets"]["iterations_per_flow"] == 10


def test_all_dims_budget_defaults_tokens():
    from e2e_agent.config import all_dims_budget_defaults

    defaults = all_dims_budget_defaults()
    assert defaults["tokens_per_job"] == 800_000


def test_all_dims_budget_defaults_wall_time():
    from e2e_agent.config import all_dims_budget_defaults

    defaults = all_dims_budget_defaults()
    assert defaults["wall_time_min"] == 45


def test_all_dims_budget_defaults_iterations():
    from e2e_agent.config import all_dims_budget_defaults

    defaults = all_dims_budget_defaults()
    assert defaults["iterations_per_flow"] == 10


def test_all_dims_budget_defaults_preserves_other_keys():
    from e2e_agent.config import all_dims_budget_defaults

    defaults = all_dims_budget_defaults()
    assert defaults["flake_runs"] == 3
    assert defaults["per_spec_exec_timeout_s"] == 300
    assert defaults["concurrency"] == 3


# --- CLI output for audit events ---


def test_a11y_report_is_surface_event():
    from e2e_agent.cli.output import is_surface_event
    from e2e_agent.events import A11yReport

    e = A11yReport(
        event_id="ev1",
        seq=1,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
    )
    assert is_surface_event(e) is True


def test_visual_regression_is_surface_event():
    from e2e_agent.cli.output import is_surface_event
    from e2e_agent.events import VisualRegression

    e = VisualRegression(
        event_id="ev2",
        seq=2,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
    )
    assert is_surface_event(e) is True


def test_lighthouse_report_is_surface_event():
    from e2e_agent.cli.output import is_surface_event
    from e2e_agent.events import LighthouseReport

    e = LighthouseReport(
        event_id="ev3",
        seq=3,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
    )
    assert is_surface_event(e) is True


def test_format_a11y_report_clean():
    from e2e_agent.cli.output import format_event_human
    from e2e_agent.events import A11yReport

    e = A11yReport(
        event_id="ev1",
        seq=1,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
        violations=0,
        critical=0,
    )
    text = format_event_human(e)
    assert "0 violations" in text


def test_format_a11y_report_with_violations():
    from e2e_agent.cli.output import format_event_human
    from e2e_agent.events import A11yReport

    e = A11yReport(
        event_id="ev1",
        seq=1,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
        violations=5,
        critical=2,
    )
    text = format_event_human(e)
    assert "5 violations" in text
    assert "2 critical" in text


def test_format_visual_regression_new_baselines():
    from e2e_agent.cli.output import format_event_human
    from e2e_agent.events import VisualRegression

    e = VisualRegression(
        event_id="ev2",
        seq=2,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
        new=3,
        changed=0,
    )
    text = format_event_human(e)
    assert "3 new" in text


def test_format_visual_regression_changed():
    from e2e_agent.cli.output import format_event_human
    from e2e_agent.events import VisualRegression

    e = VisualRegression(
        event_id="ev2",
        seq=2,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
        new=0,
        changed=2,
    )
    text = format_event_human(e)
    assert "2 changed" in text


def test_format_lighthouse_report():
    from e2e_agent.cli.output import format_event_human
    from e2e_agent.events import LighthouseReport

    e = LighthouseReport(
        event_id="ev3",
        seq=3,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
        summary="perf=95, a11y=88",
    )
    text = format_event_human(e)
    assert "Lighthouse" in text
    assert "perf=95" in text


# --- Root package exports ---


def test_root_exports_audit_types():
    from e2e_agent import AuditSummary

    assert AuditSummary is not None


def test_root_exports_audit_events():
    from e2e_agent.events import A11yReport, LighthouseReport, VisualRegression

    assert A11yReport is not None
    assert VisualRegression is not None
    assert LighthouseReport is not None


def test_root_exports_all_dims_budget():
    from e2e_agent import all_dims_budget_defaults

    assert callable(all_dims_budget_defaults)


# --- Skill digest handles audit events ---


def test_skill_digest_handles_a11y_report():
    from e2e_agent.events import A11yReport
    from e2e_agent.skill.digest import format_for_chat, is_chat_visible

    e = A11yReport(
        event_id="ev1",
        seq=1,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=0.0,
        level="info",
        violations=3,
        critical=1,
    )
    assert is_chat_visible(e) is True
    text = format_for_chat(e)
    assert text is not None
    assert "3" in text


def test_skill_digest_handles_visual_regression():
    from e2e_agent.events import VisualRegression
    from e2e_agent.skill.digest import format_for_chat, is_chat_visible

    e = VisualRegression(
        event_id="ev2",
        seq=2,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=0.0,
        level="warn",
        new=1,
        changed=2,
    )
    assert is_chat_visible(e) is True
    text = format_for_chat(e)
    assert text is not None
    assert "2" in text
