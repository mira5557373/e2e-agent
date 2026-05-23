"""RunContext: runtime object threading config through the Coordinator (spec §4.3)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Literal

from e2e_agent.checkpoint import CheckpointWriter
from e2e_agent.config import ProjectConfig
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.types import JobResult
from e2e_agent.events import BudgetExhausted, BudgetWarning, ConfirmationRequired, EventBus
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import NetworkPolicy, PathPolicy
from e2e_agent.types import JobSpec, RunReport


@dataclass
class RunContext:
    """Runtime context threading config, budgets, store, bus, policies through Coordinator and subagents."""

    job_id: str
    job: JobSpec
    config: ProjectConfig
    store: KnowledgeStore
    bus: EventBus
    budgets: BudgetLedger
    concurrency: int
    force_rerun: bool
    checkpoint: CheckpointWriter
    path_policy: PathPolicy
    network_policy: NetworkPolicy
    on_soft_overrun: Literal["stop", "continue_with_topup", "continue_unbounded"]
    cancelled: bool = False
    results: list[RunReport] = field(default_factory=list)
    _start_time: float = field(default_factory=time.monotonic, repr=False, compare=False)
    _flows_discovered: int = field(default=0, repr=False, compare=False)
    _flows_cancelled: int = field(default=0, repr=False, compare=False)
    _flows_abandoned: int = field(default=0, repr=False, compare=False)

    def request_cancel(self) -> None:
        """Set cancelled flag (safe for signal handlers)."""
        self.cancelled = True

    def record_discovered(self, count: int) -> None:
        """Increment the flows-discovered counter."""
        self._flows_discovered += count

    def record_cancelled(self) -> None:
        """Increment the flows-cancelled counter."""
        self._flows_cancelled += 1

    def record_abandoned(self) -> None:
        """Increment the flows-abandoned counter."""
        self._flows_abandoned += 1

    async def confirm_overrun_or_stop(self) -> None:
        """Handle soft budget overrun per spec §4.2."""
        if self.on_soft_overrun == "stop":
            self.cancelled = True
            self.bus.emit(
                BudgetExhausted(
                    event_id="",
                    seq=0,
                    parent_event_id=None,
                    job_id="",
                    flow_id=None,
                    subagent="coordinator",
                    timestamp=0.0,
                    level="error",
                    tokens_used=self.budgets.tokens_total,
                    tokens_limit=self.config.budgets.tokens_per_job,
                    wall_seconds=self.budgets.wall_seconds,
                    wall_limit_s=self.budgets.wall_limit_s,
                    reason="soft_cap",
                )
            )
        elif self.on_soft_overrun == "continue_unbounded":
            self.bus.emit(
                BudgetWarning(
                    event_id="",
                    seq=0,
                    parent_event_id=None,
                    job_id="",
                    flow_id=None,
                    subagent="coordinator",
                    timestamp=0.0,
                    level="warn",
                    tokens_used=self.budgets.tokens_total,
                    tokens_limit=self.config.budgets.tokens_per_job,
                    wall_seconds=self.budgets.wall_seconds,
                    wall_limit_s=self.budgets.wall_limit_s,
                )
            )
        else:  # continue_with_topup
            self.bus.emit(
                ConfirmationRequired(
                    event_id="",
                    seq=0,
                    parent_event_id=None,
                    job_id="",
                    flow_id=None,
                    subagent="coordinator",
                    timestamp=0.0,
                    level="warn",
                    prompt="Soft budget cap reached. Continue?",
                    options=["stop", "continue"],
                    default="stop",
                    timeout_ms=30_000,
                )
            )
            # P1: no interactive handler. P2+ will await a ConfirmationResponse
            # from the CLI skill or web service. Until then, fall back to cancel.
            self.cancelled = True

    def build_result(self) -> JobResult:
        """Snapshot self.results + self.budgets into a JobResult (spec §4.3)."""
        if not self.results and (self._flows_cancelled > 0 or self._flows_abandoned > 0):
            status: Literal["success", "partial", "failed"] = "failed"
        elif self._flows_cancelled > 0 or self._flows_abandoned > 0:
            status = "partial"
        else:
            status = "success"
        return JobResult(
            job_id=self.job_id,
            status=status,
            results=list(self.results),
            budget=self.budgets.summary(),
            flows_discovered=self._flows_discovered,
            flows_completed=len(self.results),
            flows_abandoned=self._flows_abandoned,
            flows_cancelled=self._flows_cancelled,
            duration_ms=int((time.monotonic() - self._start_time) * 1000),
        )
