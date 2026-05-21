"""ProjectConfig pydantic model + YAML loading helpers (spec §4.3 ProjectConfig).

Pydantic v2 BaseModel chosen because the config comes from user-authored YAML and
needs validation; internal contracts use plain dataclasses (see types.py).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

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
    destructive_methods: list[str] = Field(default_factory=lambda: ["POST", "PUT", "PATCH", "DELETE"])
    destructive_path_allowlist: list[str] = Field(default_factory=list)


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

    @classmethod
    def model_validate(cls, data, **kw):  # type: ignore[override]
        try:
            return super().model_validate(data, **kw)
        except ValidationError as e:
            raise ConfigError(str(e)) from e
