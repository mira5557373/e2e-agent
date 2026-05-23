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
