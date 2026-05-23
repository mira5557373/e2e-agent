"""CoordinatorSession: run_job orchestrator (spec section 4.2)."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Literal

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import AuthorConfig, ValidationResult
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.coverage import coverage_skip, update_coverage
from e2e_agent.coordinator.dispatch import run_one_flow
from e2e_agent.coordinator.repair import build_repair_flow, load_repair_targets, read_spec_content
from e2e_agent.coordinator.types import CoordinatorConfig, JobResult
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    EventBus,
    FlowCancelled,
    JobCompleted,
    JobFailed,
    JobStarted,
    RepairStarted,
)
from e2e_agent.exceptions import IndexerError
from e2e_agent.explorer.session import ExplorerSession
from e2e_agent.explorer.types import ExplorerConfig
from e2e_agent.indexer.types import ProjectIndex
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import FlowSpec, JobSpec, RunReport


class CoordinatorSession:
    """Deterministic Python orchestrator. Does not invoke Claude."""

    def __init__(
        self,
        config: CoordinatorConfig,
        bus: EventBus,
        store: KnowledgeStore | None = None,
        *,
        indexer: Callable[..., Awaitable[ProjectIndex]] | None = None,
        runner: Callable[[str, str], Awaitable[RunResult]] | None = None,
        validator: Callable[[], Awaitable[ValidationResult]] | None = None,
    ) -> None:
        self._config = config
        self._bus = bus
        self._store = store
        self._indexer = indexer or self._default_indexer
        self._runner = runner
        self._validator = validator
        self._cancelled = False
        self._last_explore_error = ""

    def cancel(self) -> None:
        """Request graceful cancellation of the current or next run_job."""
        self._cancelled = True

    async def run_job(self, job: JobSpec) -> JobResult:
        """Execute a full job: index -> explore -> dispatch flows."""
        start = time.monotonic()
        self._emit_job_started(job)
        ledger = BudgetLedger(self._config.budgets)

        # Phase 1+2: Index + Discover (skip in repair mode)
        if job.mode == "repair":
            flows = self._build_repair_flows(job)
            self._emit_repair_started(flows, job)
        else:
            # Phase 1: Index
            try:
                project_root = Path(self._config.project_root)
                index = await self._indexer(project_root, self._store, self._bus)
            except IndexerError as exc:
                self._emit_job_failed("indexer_unrecoverable", str(exc))
                return self._failed_result(job.job_id, ledger, start)

            # Phase 2: Explore
            flows = await self._discover_flows(index, job)
            if flows is None:
                self._emit_job_failed(
                    "exploration_failed",
                    self._last_explore_error or "explorer raised",
                )
                return self._failed_result(job.job_id, ledger, start)

        # Explore-only mode
        if job.mode == "explore":
            self._emit_job_completed("success", 0, 0.0)
            return JobResult(
                job_id=job.job_id,
                status="success",
                results=[],
                budget=ledger.summary(),
                flows_discovered=len(flows),
                flows_completed=0,
                flows_abandoned=0,
                flows_cancelled=0,
                duration_ms=self._elapsed_ms(start),
            )

        if not flows:
            self._emit_job_completed("success", 0, 0.0)
            return JobResult(
                job_id=job.job_id,
                status="success",
                results=[],
                budget=ledger.summary(),
                flows_discovered=0,
                flows_completed=0,
                flows_abandoned=0,
                flows_cancelled=0,
                duration_ms=self._elapsed_ms(start),
            )

        # Phase 3: Dispatch
        results, abandoned, cancelled = await self._dispatch_flows(
            flows,
            job,
            ledger,
        )

        # Phase 4: Complete
        status = self._compute_status(results, abandoned, cancelled)
        if status == "failed":
            self._emit_job_failed("all_flows_failed_or_cancelled", "no flows completed")
        else:
            self._emit_job_completed(status, len(results), 0.0)

        return JobResult(
            job_id=job.job_id,
            status=status,
            results=results,
            budget=ledger.summary(),
            flows_discovered=len(flows),
            flows_completed=len(results),
            flows_abandoned=abandoned,
            flows_cancelled=cancelled,
            duration_ms=self._elapsed_ms(start),
        )

    # ------------------------------------------------------------------
    # Internal phases
    # ------------------------------------------------------------------

    async def _discover_flows(
        self,
        index: ProjectIndex,
        job: JobSpec,
    ) -> list[FlowSpec] | None:
        """Run the Explorer to discover candidate flows."""
        explorer_store = None if job.force_rerun else self._store
        explorer = ExplorerSession(
            index=index,
            config=ExplorerConfig(
                base_url=self._config.base_url,
                prompt=job.prompt,
                auth_roles=[r.name for r in self._config.auth_roles],
            ),
            bus=self._bus,
            store=explorer_store,
        )
        try:
            return await explorer.discover_all()
        except Exception as exc:
            self._last_explore_error = str(exc)
            return None

    def _build_repair_flows(self, job: JobSpec) -> list[FlowSpec]:
        """Build FlowSpec list from repair target paths."""
        targets = load_repair_targets(job.target_paths, self._config.project_root)
        flows: list[FlowSpec] = []
        for target in targets:
            flow = build_repair_flow(target, self._config.base_url)
            flows.append(flow)
        return flows

    def _emit_repair_started(self, flows: list[FlowSpec], job: JobSpec) -> None:
        for flow in flows:
            spec_path = flow.related_files[0] if flow.related_files else ""
            self._bus.emit(
                RepairStarted(
                    event_id="",
                    seq=0,
                    parent_event_id=None,
                    job_id="",
                    flow_id=flow.id,
                    subagent="coordinator",
                    timestamp=0.0,
                    level="info",
                    spec_path=spec_path,
                    target_count=len(flows),
                )
            )

    async def _dispatch_flows(
        self,
        flows: list[FlowSpec],
        job: JobSpec,
        ledger: BudgetLedger,
    ) -> tuple[list[RunReport], int, int]:
        """Dispatch each flow through Author -> Debugger, tracking budgets."""
        results: list[RunReport] = []
        abandoned = 0
        cancelled = 0
        soft_warned = False

        for flow in flows:
            # Check cancellation
            if self._cancelled:
                self._emit_flow_cancelled(flow, "user_cancelled")
                cancelled += 1
                continue

            # Check hard budget cap
            if ledger.exhausted_hard():
                self._emit_budget_exhausted(ledger)
                self._emit_flow_cancelled(flow, "budget_exhausted")
                cancelled += 1
                continue

            # Check soft budget cap
            if not soft_warned and ledger.exhausted_soft():
                soft_warned = True
                if self._config.on_soft_overrun == "stop":
                    self._emit_budget_exhausted(ledger)
                    self._cancelled = True
                    self._emit_flow_cancelled(flow, "budget_exhausted")
                    cancelled += 1
                    continue
                else:
                    self._emit_budget_warning(ledger)

            # Check coverage skip
            if coverage_skip(flow, self._store, job.force_rerun):
                continue

            # Build subagent sessions and dispatch
            author = self._build_author()
            debugger = self._build_debugger(ledger)

            existing_content: str | None = None
            if job.mode == "repair" and flow.related_files:
                existing_content = read_spec_content(flow.related_files[0])

            report, outcome = await run_one_flow(
                flow,
                author=author,
                debugger=debugger,
                bus=self._bus,
                budgets=ledger,
                mode=job.mode,
                force_overwrite=self._config.force_overwrite,
                existing_content=existing_content,
            )

            # Record estimated token usage for the dispatched flow
            ledger.record_tokens("author", flow.estimated_tokens // 2)
            ledger.record_tokens("debugger", flow.estimated_tokens // 2)

            if outcome == "abandoned":
                abandoned += 1
            elif report is not None:
                results.append(report)
                update_coverage(flow, self._store, report.status)

            # Post-dispatch budget check: emit warnings for observability
            if not soft_warned and ledger.exhausted_soft():
                soft_warned = True
                if self._config.on_soft_overrun == "stop":
                    self._emit_budget_exhausted(ledger)
                    self._cancelled = True
                else:
                    self._emit_budget_warning(ledger)

        return results, abandoned, cancelled

    # ------------------------------------------------------------------
    # Subagent factory methods
    # ------------------------------------------------------------------

    def _build_author(self) -> AuthorSession:
        return AuthorSession(
            config=AuthorConfig(
                test_dir=self._config.test_dir,
                base_url=self._config.base_url,
                selector_strategy=self._config.selector_strategy,
                viewports=self._config.viewports,
                a11y=self._config.a11y,
                visual_regression=self._config.visual_regression,
            ),
            bus=self._bus,
            validator=self._validator,
        )

    def _build_debugger(self, ledger: BudgetLedger) -> DebuggerSession:
        async def noop_runner(path: str, content: str) -> RunResult:
            return RunResult(
                exit_code=1,
                stdout="",
                stderr="no runner configured",
                duration_ms=0,
                status="error",
            )

        return DebuggerSession(
            config=DebuggerConfig(
                max_iterations=self._config.budgets.iterations_per_flow,
                flake_runs=self._config.budgets.flake_runs,
                per_spec_timeout_s=self._config.budgets.per_spec_exec_timeout_s,
                a11y=self._config.a11y,
                visual_regression=self._config.visual_regression,
            ),
            bus=self._bus,
            runner=self._runner or noop_runner,
            store=self._store,
        )

    # ------------------------------------------------------------------
    # Default indexer (used when no mock is injected)
    # ------------------------------------------------------------------

    @staticmethod
    async def _default_indexer(
        project_root: Path,
        store: KnowledgeStore | None,
        bus: EventBus | None,
    ) -> ProjectIndex:
        from e2e_agent.indexer import build_or_load_incremental

        return await build_or_load_incremental(project_root, store, bus)

    # ------------------------------------------------------------------
    # Status computation
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_status(
        results: list[RunReport],
        abandoned: int,
        cancelled: int,
    ) -> Literal["success", "partial", "failed"]:
        if not results and (cancelled > 0 or abandoned > 0):
            return "failed"
        if cancelled > 0 or abandoned > 0:
            return "partial"
        return "success"

    @staticmethod
    def _elapsed_ms(start: float) -> int:
        return int((time.monotonic() - start) * 1000)

    def _failed_result(
        self,
        job_id: str,
        ledger: BudgetLedger,
        start: float,
    ) -> JobResult:
        return JobResult(
            job_id=job_id,
            status="failed",
            results=[],
            budget=ledger.summary(),
            flows_discovered=0,
            flows_completed=0,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=self._elapsed_ms(start),
        )

    # ------------------------------------------------------------------
    # Event emission helpers
    # ------------------------------------------------------------------

    def _emit_job_started(self, job: JobSpec) -> None:
        self._bus.emit(
            JobStarted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                mode=job.mode,
            )
        )

    def _emit_job_completed(
        self,
        status: str,
        result_count: int,
        total_usd: float,
    ) -> None:
        self._bus.emit(
            JobCompleted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                status=status,
                result_count=result_count,
                total_usd=total_usd,
            )
        )

    def _emit_job_failed(self, reason: str, error: str) -> None:
        self._bus.emit(
            JobFailed(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="error",
                reason=reason,
                error=error,
            )
        )

    def _emit_flow_cancelled(self, flow: FlowSpec, reason: str) -> None:
        self._bus.emit(
            FlowCancelled(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow.id,
                subagent="coordinator",
                timestamp=0.0,
                level="warn",
                reason=reason,
            )
        )

    def _emit_budget_warning(self, ledger: BudgetLedger) -> None:
        self._bus.emit(
            BudgetWarning(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="warn",
                tokens_used=ledger.tokens_total,
                tokens_limit=self._config.budgets.tokens_per_job,
                wall_seconds=ledger.wall_seconds,
                wall_limit_s=ledger.wall_limit_s,
            )
        )

    def _emit_budget_exhausted(self, ledger: BudgetLedger) -> None:
        reason = (
            "tokens"
            if ledger.tokens_total >= self._config.budgets.tokens_per_job
            else "wall_time"
            if ledger.wall_seconds >= ledger.wall_limit_s
            else "soft_cap"
        )
        self._bus.emit(
            BudgetExhausted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="error",
                tokens_used=ledger.tokens_total,
                tokens_limit=self._config.budgets.tokens_per_job,
                wall_seconds=ledger.wall_seconds,
                wall_limit_s=ledger.wall_limit_s,
                reason=reason,
            )
        )
