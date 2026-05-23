"""ProjectConfig pydantic model + YAML loading helpers (spec §4.3 ProjectConfig).

Pydantic v2 BaseModel chosen because the config comes from user-authored YAML and
needs validation; internal contracts use plain dataclasses (see types.py).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from e2e_agent.enums import SelectorStrategy
from e2e_agent.exceptions import ConfigError


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)


class ViewportModel(_Strict):
    name: str
    width: int
    height: int
    device_scale_factor: float = 1.0
    is_mobile: bool = False


class BudgetConfigModel(_Strict):
    tokens_per_job: int = 500_000
    usd_per_job_soft: float | None = None
    wall_time_min: int = 30
    iterations_per_flow: int = 8
    concurrency: int = 3
    flake_runs: int = 3
    per_spec_exec_timeout_s: int = 300
    pricing_overrides: dict[str, dict[str, float]] = Field(default_factory=dict)


class AuthRoleModel(_Strict):
    name: str
    login_recipe: str | None = None
    storage_state_path: str | None = None
    env_email: str | None = None
    env_password: str | None = None
    env_storage_state: str | None = None


class NetworkPolicyModel(_Strict):
    base_url: str
    allow_domains: list[str] = Field(default_factory=list)
    deny_domains: list[str] = Field(default_factory=list)
    block_external_by_default: bool = True
    dry_run_destructive: bool = False
    destructive_methods: list[str] = Field(
        default_factory=lambda: ["POST", "PUT", "PATCH", "DELETE"]
    )
    destructive_path_allowlist: list[str] = Field(default_factory=list)

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, v: str) -> str:
        from urllib.parse import urlparse

        parsed = urlparse(v)
        if parsed.scheme not in ("http", "https"):
            raise ValueError(f"base_url must use http or https scheme, got {parsed.scheme!r}")
        if not parsed.netloc:
            raise ValueError("base_url must include a host")
        return v


class RunnerConfigModel(_Strict):
    mode: Literal["managed", "byo"] = "managed"
    workers: int = 1
    headed: bool = False
    base_branch: str | None = None


class ProjectConfig(_Strict):
    version: int
    project_root: str
    test_dir: str
    base_url: str
    viewports: list[ViewportModel]
    selector_strategy: SelectorStrategy
    visual_regression: bool
    a11y: bool
    budgets: BudgetConfigModel = Field(default_factory=BudgetConfigModel)
    auth_roles: list[AuthRoleModel] = Field(default_factory=list)
    credentials_env: str
    network_policy: NetworkPolicyModel
    runner: RunnerConfigModel = Field(default_factory=RunnerConfigModel)

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, v: str) -> str:
        from urllib.parse import urlparse

        parsed = urlparse(v)
        if parsed.scheme not in ("http", "https"):
            raise ValueError(f"base_url must use http or https scheme, got {parsed.scheme!r}")
        if not parsed.netloc:
            raise ValueError("base_url must include a host")
        return v

    @classmethod
    def model_validate(cls, data, **kw):  # type: ignore[override]
        try:
            return super().model_validate(data, **kw)
        except ValidationError as e:
            raise ConfigError(str(e)) from e


def default_config_dict() -> dict[str, Any]:
    """Return a dict for a brand-new P2 default config (all 3 dimensions on).

    Used by `e2e-agent init` to scaffold .e2e-agent/config.yaml.
    Budget defaults are the all-3-dims values per spec section 4.6.
    """
    return {
        "version": 1,
        "project_root": ".",
        "test_dir": "tests",
        "base_url": "http://localhost:3000",
        "viewports": [
            {"name": "desktop", "width": 1280, "height": 800},
            {"name": "mobile", "width": 375, "height": 812, "is_mobile": True},
        ],
        "selector_strategy": "role_text_then_testid",
        "visual_regression": True,
        "a11y": True,
        "budgets": {
            "tokens_per_job": 800_000,
            "wall_time_min": 45,
            "iterations_per_flow": 10,
        },
        "auth_roles": [],
        "credentials_env": ".env.e2e",
        "network_policy": {
            "base_url": "http://localhost:3000",
            "allow_domains": [],
            "deny_domains": [],
        },
        "runner": {},
    }


def all_dims_budget_defaults() -> dict[str, Any]:
    """Return budget defaults for all-3-dimensions mode (spec section 4.6)."""
    return {
        "tokens_per_job": 800_000,
        "usd_per_job_soft": None,
        "wall_time_min": 45,
        "iterations_per_flow": 10,
        "concurrency": 3,
        "flake_runs": 3,
        "per_spec_exec_timeout_s": 300,
        "pricing_overrides": {},
    }


def load_config(path: Path) -> ProjectConfig:
    """Load and validate a ProjectConfig from a YAML file. Raises ConfigError on any failure."""
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError as e:
        raise ConfigError(f"config not found: {path}") from e
    except OSError as e:
        raise ConfigError(f"could not read config {path}: {e}") from e
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as e:
        raise ConfigError(f"malformed YAML in {path}: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError(f"config file {path} must contain a YAML mapping at the root")
    return ProjectConfig.model_validate(data)
