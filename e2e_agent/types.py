"""Shared types: ToolResult, subagent contracts, component types.

Internal contracts are dataclasses (no runtime validation needed; built by code).
User-facing config types (ProjectConfig) live in config.py and use pydantic.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Generic, Literal, TypeVar

from e2e_agent.audit.types import AuditSummary
from e2e_agent.enums import EntryKind, ErrorKind, FailureKind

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


SCHEMA_VERSION = 1


@dataclass
class KnowledgeEntry:
    """A single entry in the KnowledgeStore (spec section 4.5)."""

    kind: EntryKind
    key: str
    sha: str
    payload: dict[str, Any]
    version_counter: int = 1
    schema_version: int = SCHEMA_VERSION
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    last_accessed_at: float = field(default_factory=time.time)
    size_bytes: int = 0


@dataclass
class FlowSpec:
    """Explorer's output unit — one candidate test flow (spec §4.3)."""

    id: str
    title: str
    start_url: str
    role: str | None
    priority: Literal["p0", "p1", "p2"]
    prerequisites: list[str]
    required_data: dict[str, Any]
    required_fixtures: list[str]
    must_assert: list[str]
    related_routes: list[str]
    related_files: list[str]
    estimated_tokens: int
    tags: list[str]
    version: int = SCHEMA_VERSION
    human_hints: list[str] = field(default_factory=list)


@dataclass
class DraftSpec:
    """Author's output unit — a Playwright spec file draft (spec §4.3)."""

    path: str
    content: str
    imports: list[str]
    fixtures_used: list[str]
    page_object_deps: list[str]
    selectors_used: dict[str, str]
    assertion_plan: list[str]
    version: int = SCHEMA_VERSION


@dataclass
class ClassifiedFailure:
    kind: FailureKind
    confidence: float
    rationale: str
    suggested_fix: Literal["selector_swap", "add_wait", "refresh_auth", "none", "escalate_human"]


@dataclass
class RunArtifacts:
    trace_zip_url: str | None
    video_url: str | None
    html_report_url: str | None
    screenshots: list[str]
    har_url: str | None
    raw_logs_url: str | None
    a11y_report_url: str | None = None
    visual_diffs_url: str | None = None


@dataclass
class FailureSummary:
    classes: list[ClassifiedFailure]
    excerpt: str
    suggested_owner: Literal["test", "app", "infrastructure"]
    screenshot_url: str | None
    trace_url: str | None
    console_log_url: str | None
    network_log_url: str | None
    raw_report_url: str


@dataclass
class BudgetUsage:
    tokens: dict[str, int]
    usd: dict[str, float]
    wall_seconds: float
    iterations: int


@dataclass
class RunReport:
    """Debugger's output unit — one flow's final state (spec §4.3)."""

    flow_id: str
    test_id: str
    status: Literal["green", "flaky", "red", "abandoned"]
    iterations: int
    flake_runs_passed: int
    duration_ms: int
    playwright_version: str
    final_path: str | None
    failure: FailureSummary | None
    artifacts: RunArtifacts
    cost: BudgetUsage
    diff_vs_prior_green: str | None
    audit_summary: AuditSummary | None = None
    version: int = SCHEMA_VERSION


@dataclass
class JobSpec:
    job_id: str
    mode: Literal["run", "repair", "explore"]
    prompt: str | None
    scope: list[str]
    target_paths: list[str]
    force_rerun: bool = False
