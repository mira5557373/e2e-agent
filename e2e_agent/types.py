"""Shared types: ToolResult, subagent contracts, component types.

Internal contracts are dataclasses (no runtime validation needed; built by code).
User-facing config types (ProjectConfig) live in config.py and use pydantic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Generic, Literal, TypeVar

from e2e_agent.enums import ErrorKind

T = TypeVar("T")


@dataclass
class ToolResult(Generic[T]):
    """Uniform envelope returned by every @tool (spec §6.1)."""

    ok: bool
    value: T | None = None
    error: str | None = None
    error_kind: ErrorKind | None = None
    warnings: list[str] = field(default_factory=list)
    duration_ms: int = 0
    correlation_id: str = ""
    tool_version: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Viewport:
    name: str
    width: int
    height: int
    device_scale_factor: float = 1.0
    is_mobile: bool = False


@dataclass
class BudgetConfig:
    """Per-project budgets. Spec §4.6 single-dim defaults."""

    tokens_per_job: int = 500_000
    usd_per_job_soft: float | None = None
    wall_time_min: int = 30
    iterations_per_flow: int = 8
    concurrency: int = 3
    flake_runs: int = 3
    per_spec_exec_timeout_s: int = 300
    pricing_overrides: dict[str, dict[str, float]] = field(default_factory=dict)


@dataclass
class AuthRole:
    name: str
    login_recipe: str | None = None
    storage_state_path: str | None = None
    env_email: str | None = None
    env_password: str | None = None
    env_storage_state: str | None = None


@dataclass
class RunnerConfig:
    mode: Literal["managed", "byo"] = "managed"
    workers: int = 1
    headed: bool = False
    base_branch: str | None = None
