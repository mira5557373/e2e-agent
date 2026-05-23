from pathlib import Path

import pytest

from e2e_agent.config import ProjectConfig, default_config_dict, load_config
from e2e_agent.exceptions import ConfigError


def test_minimal_config_loads_with_defaults() -> None:
    cfg = ProjectConfig.model_validate(
        {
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
        }
    )
    assert cfg.test_dir == "tests"
    assert cfg.budgets.tokens_per_job == 500_000
    assert cfg.runner.mode == "managed"


def test_invalid_selector_strategy_rejected() -> None:
    with pytest.raises(ConfigError):
        ProjectConfig.model_validate(
            {
                "version": 1,
                "project_root": ".",
                "test_dir": "tests",
                "base_url": "http://x",
                "viewports": [],
                "selector_strategy": "INVALID",
                "visual_regression": False,
                "a11y": False,
                "budgets": {},
                "auth_roles": [],
                "credentials_env": ".env.e2e",
                "network_policy": {"base_url": "http://x", "allow_domains": [], "deny_domains": []},
                "runner": {},
            }
        )


def test_unknown_field_rejected() -> None:
    with pytest.raises(ConfigError):
        ProjectConfig.model_validate(
            {
                "version": 1,
                "project_root": ".",
                "test_dir": "tests",
                "base_url": "http://x",
                "viewports": [],
                "selector_strategy": "role_text_then_testid",
                "visual_regression": False,
                "a11y": False,
                "budgets": {},
                "auth_roles": [],
                "credentials_env": ".env.e2e",
                "network_policy": {"base_url": "http://x", "allow_domains": [], "deny_domains": []},
                "runner": {},
                "totally_unknown_field": "boom",
            }
        )


def test_default_config_dict_roundtrips() -> None:
    d = default_config_dict()
    cfg = ProjectConfig.model_validate(d)
    assert cfg.selector_strategy.value == "role_text_then_testid"
    assert cfg.budgets.tokens_per_job == 500_000


def test_load_config_from_yaml_file(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(
        """
version: 1
project_root: .
test_dir: tests
base_url: http://localhost:3000
viewports:
  - { name: desktop, width: 1280, height: 800 }
  - { name: mobile,  width: 375,  height: 812 }
selector_strategy: role_text_then_testid
visual_regression: false
a11y: false
budgets: {}
auth_roles: []
credentials_env: .env.e2e
network_policy:
  base_url: http://localhost:3000
  allow_domains: []
  deny_domains: []
runner: {}
""".strip()
    )
    cfg = load_config(path)
    assert len(cfg.viewports) == 2
    assert cfg.viewports[1].name == "mobile"


def test_load_config_missing_file_raises_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_config(tmp_path / "does-not-exist.yaml")


def test_load_config_malformed_yaml_raises_config_error(tmp_path: Path) -> None:
    p = tmp_path / "bad.yaml"
    p.write_text("not: : yaml: :")
    with pytest.raises(ConfigError):
        load_config(p)


def test_load_config_empty_file_raises_config_error(tmp_path: Path) -> None:
    # yaml.safe_load("") returns None, which is not a mapping at the root.
    p = tmp_path / "empty.yaml"
    p.write_text("")
    with pytest.raises(ConfigError, match="mapping at the root"):
        load_config(p)


def test_load_config_top_level_list_rejected(tmp_path: Path) -> None:
    # YAML root is a sequence, not a mapping — must be rejected.
    p = tmp_path / "list.yaml"
    p.write_text("- one\n- two\n")
    with pytest.raises(ConfigError, match="mapping at the root"):
        load_config(p)


class TestBaseUrlValidation:
    def test_rejects_ftp_scheme(self):
        d = default_config_dict()
        d["base_url"] = "ftp://example.com"
        with pytest.raises(ConfigError, match="base_url"):
            ProjectConfig.model_validate(d)

    def test_rejects_missing_host(self):
        d = default_config_dict()
        d["base_url"] = "http://"
        with pytest.raises(ConfigError, match="base_url"):
            ProjectConfig.model_validate(d)

    def test_rejects_bare_string(self):
        d = default_config_dict()
        d["base_url"] = "not-a-url"
        with pytest.raises(ConfigError, match="base_url"):
            ProjectConfig.model_validate(d)

    def test_accepts_http_localhost(self):
        d = default_config_dict()
        d["base_url"] = "http://localhost:3000"
        cfg = ProjectConfig.model_validate(d)
        assert cfg.base_url == "http://localhost:3000"

    def test_accepts_https_with_port(self):
        d = default_config_dict()
        d["base_url"] = "https://app.example.com:8080"
        cfg = ProjectConfig.model_validate(d)
        assert cfg.base_url == "https://app.example.com:8080"

    def test_rejects_invalid_network_policy_base_url(self):
        d = default_config_dict()
        d["network_policy"]["base_url"] = "ftp://example.com"
        with pytest.raises(ConfigError, match="base_url"):
            ProjectConfig.model_validate(d)

    def test_rejects_invalid_base_url_from_yaml(self, tmp_path):
        p = tmp_path / "bad_url.yaml"
        p.write_text(
            """
version: 1
project_root: .
test_dir: tests
base_url: ftp://example.com
viewports:
  - { name: desktop, width: 1280, height: 800 }
selector_strategy: role_text_then_testid
visual_regression: false
a11y: false
budgets: {}
auth_roles: []
credentials_env: .env.e2e
network_policy:
  base_url: http://localhost:3000
  allow_domains: []
  deny_domains: []
runner: {}
""".strip()
        )
        with pytest.raises(ConfigError, match="base_url"):
            load_config(p)
