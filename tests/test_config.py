import pytest

from e2e_agent.config import ProjectConfig
from e2e_agent.exceptions import ConfigError


def test_minimal_config_loads_with_defaults() -> None:
    cfg = ProjectConfig.model_validate({
        "version": 1,
        "project_root": ".",
        "test_dir": "tests",
        "base_url": "http://localhost:3000",
        "viewports": [{"name": "desktop", "width": 1280, "height": 800}],
        "selector_strategy": "role_text_then_testid",
        "visual_regression": False,
        "a11y": False,
        "budgets": {},
        "auth_roles": [],
        "credentials_env": ".env.e2e",
        "network_policy": {
            "base_url": "http://localhost:3000",
            "allow_domains": [],
            "deny_domains": [],
        },
        "runner": {},
    })
    assert cfg.test_dir == "tests"
    assert cfg.budgets.tokens_per_job == 500_000
    assert cfg.runner.mode == "managed"


def test_invalid_selector_strategy_rejected() -> None:
    with pytest.raises(ConfigError):
        ProjectConfig.model_validate({
            "version": 1,
            "project_root": ".",
            "test_dir": "tests",
            "base_url": "x",
            "viewports": [],
            "selector_strategy": "INVALID",
            "visual_regression": False,
            "a11y": False,
            "budgets": {},
            "auth_roles": [],
            "credentials_env": ".env.e2e",
            "network_policy": {"base_url": "x", "allow_domains": [], "deny_domains": []},
            "runner": {},
        })


def test_unknown_field_rejected() -> None:
    with pytest.raises(ConfigError):
        ProjectConfig.model_validate({
            "version": 1,
            "project_root": ".",
            "test_dir": "tests",
            "base_url": "x",
            "viewports": [],
            "selector_strategy": "role_text_then_testid",
            "visual_regression": False,
            "a11y": False,
            "budgets": {},
            "auth_roles": [],
            "credentials_env": ".env.e2e",
            "network_policy": {"base_url": "x", "allow_domains": [], "deny_domains": []},
            "runner": {},
            "totally_unknown_field": "boom",
        })
