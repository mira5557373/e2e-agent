"""Convert DebuggerResult to RunReport (spec section 4.3)."""

from __future__ import annotations

import hashlib

from e2e_agent.debugger.types import DebuggerResult
from e2e_agent.types import (
    BudgetUsage,
    FailureSummary,
    FlowSpec,
    RunArtifacts,
    RunReport,
)


def build_run_report(
    flow: FlowSpec,
    result: DebuggerResult,
    budget: BudgetUsage,
) -> RunReport:
    """Build a RunReport from a completed debugger result."""
    test_id = _compute_test_id(flow.id, result.final_path)

    failure: FailureSummary | None = None
    if result.failure_summary:
        failure = FailureSummary(
            classes=list(result.failure_summary),
            excerpt=result.abandon_reason or result.status,
            suggested_owner="test" if result.status != "abandoned" else "infrastructure",
            screenshot_url=None,
            trace_url=None,
            console_log_url=None,
            network_log_url=None,
            raw_report_url="",
        )

    return RunReport(
        flow_id=flow.id,
        test_id=test_id,
        status=result.status,
        iterations=result.iterations,
        flake_runs_passed=result.flake_runs_passed,
        duration_ms=result.duration_ms,
        playwright_version="unknown",
        final_path=result.final_path,
        failure=failure,
        artifacts=RunArtifacts(
            trace_zip_url=None,
            video_url=None,
            html_report_url=None,
            screenshots=[],
            har_url=None,
            raw_logs_url=None,
        ),
        cost=budget,
        diff_vs_prior_green=None,
        audit_summary=result.audit_results,
    )


def _compute_test_id(flow_id: str, final_path: str | None) -> str:
    """Deterministic 16-char hex ID from flow_id and final_path."""
    raw = f"{flow_id}|{final_path or ''}|unknown"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]
