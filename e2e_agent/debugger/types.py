"""Debugger-specific types: config, run results, fix proposals, iteration records."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from e2e_agent.audit.types import AuditSummary
from e2e_agent.enums import FailureKind
from e2e_agent.types import ClassifiedFailure


@dataclass
class DebuggerConfig:
    max_iterations: int = 8
    flake_runs: int = 3
    per_spec_timeout_s: int = 300
    a11y: bool = False
    visual_regression: bool = False


@dataclass
class RunResult:
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    status: Literal["passed", "failed", "error"]
    trace_path: str | None = None
    screenshot_paths: list[str] = field(default_factory=list)
    console_log: list[str] = field(default_factory=list)
    network_log: list[str] = field(default_factory=list)


@dataclass
class FixProposal:
    diff: str
    description: str
    target_kind: FailureKind
    patched_content: str


@dataclass
class IterationRecord:
    iteration: int
    run_result: RunResult
    classification: ClassifiedFailure | None = None
    fix_applied: FixProposal | None = None


@dataclass
class FlakeResult:
    total_runs: int
    passed: int
    failed_results: list[RunResult] = field(default_factory=list)


@dataclass
class DebuggerResult:
    ok: bool
    status: Literal["green", "flaky", "red", "abandoned"]
    iterations: int
    flake_runs_passed: int = 0
    final_content: str | None = None
    final_path: str | None = None
    failure_summary: list[ClassifiedFailure] = field(default_factory=list)
    iteration_history: list[IterationRecord] = field(default_factory=list)
    compile_error: bool = False
    abandon_reason: str | None = None
    duration_ms: int = 0
    audit_results: AuditSummary | None = None
