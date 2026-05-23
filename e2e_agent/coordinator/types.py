"""Coordinator-specific types: config and result dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from e2e_agent.enums import SelectorStrategy
from e2e_agent.types import AuthRole, BudgetConfig, BudgetUsage, RunReport, Viewport


@dataclass
class CoordinatorConfig:
    """Coordinator configuration derived from ProjectConfig + JobSpec."""

    project_root: str
    test_dir: str
    base_url: str
    selector_strategy: SelectorStrategy = SelectorStrategy.ROLE_TEXT_THEN_TESTID
    viewports: list[Viewport] = field(default_factory=list)
    budgets: BudgetConfig = field(default_factory=BudgetConfig)
    auth_roles: list[AuthRole] = field(default_factory=list)
    concurrency: int = 1
    on_soft_overrun: Literal["stop", "continue_with_topup", "continue_unbounded"] = "stop"
    force_overwrite: bool = False
    visual_regression: bool = False
    a11y: bool = False


@dataclass
class JobResult:
    """Final result of a Coordinator run_job invocation."""

    job_id: str
    status: Literal["success", "partial", "failed"]
    results: list[RunReport]
    budget: BudgetUsage
    flows_discovered: int
    flows_completed: int
    flows_abandoned: int
    flows_cancelled: int
    duration_ms: int
