"""run command: execute the test authoring agent."""

from __future__ import annotations

from pathlib import Path

from ulid import ULID

from e2e_agent.config import ProjectConfig, load_config
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.types import AuthRole, BudgetConfig, JobSpec, Viewport


def load_project_config(project_root: Path) -> ProjectConfig:
    """Load ProjectConfig from the standard .e2e-agent/config.yaml location."""
    return load_config(project_root / ".e2e-agent" / "config.yaml")


def build_job_spec(
    *,
    prompt: str | None,
    scope: list[str],
    mode: str,
) -> JobSpec:
    """Create a JobSpec with a fresh ULID job_id."""
    return JobSpec(
        job_id=str(ULID()),
        mode=mode,
        prompt=prompt,
        scope=scope,
        target_paths=[],
    )


def build_coordinator_config(
    cfg: ProjectConfig,
    project_root: Path,
) -> CoordinatorConfig:
    """Map a ProjectConfig into a CoordinatorConfig dataclass."""
    viewports = [
        Viewport(
            name=v.name,
            width=v.width,
            height=v.height,
            device_scale_factor=v.device_scale_factor,
            is_mobile=v.is_mobile,
        )
        for v in cfg.viewports
    ]
    auth_roles = [
        AuthRole(
            name=r.name,
            login_recipe=r.login_recipe,
            storage_state_path=r.storage_state_path,
            env_email=r.env_email,
            env_password=r.env_password,
            env_storage_state=r.env_storage_state,
        )
        for r in cfg.auth_roles
    ]
    budgets = BudgetConfig(
        tokens_per_job=cfg.budgets.tokens_per_job,
        usd_per_job_soft=cfg.budgets.usd_per_job_soft,
        wall_time_min=cfg.budgets.wall_time_min,
        iterations_per_flow=cfg.budgets.iterations_per_flow,
        concurrency=cfg.budgets.concurrency,
        flake_runs=cfg.budgets.flake_runs,
        per_spec_exec_timeout_s=cfg.budgets.per_spec_exec_timeout_s,
        pricing_overrides=cfg.budgets.pricing_overrides,
    )
    return CoordinatorConfig(
        project_root=str(project_root),
        test_dir=cfg.test_dir,
        base_url=cfg.base_url,
        selector_strategy=cfg.selector_strategy,
        viewports=viewports,
        budgets=budgets,
        auth_roles=auth_roles,
        concurrency=1,
    )
