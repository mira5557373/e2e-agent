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
