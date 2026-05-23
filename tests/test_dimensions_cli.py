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
