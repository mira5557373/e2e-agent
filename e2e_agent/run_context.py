"""RunContext: runtime object threading config through the Coordinator (spec §4.3)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Literal

from e2e_agent.checkpoint import CheckpointWriter
from e2e_agent.config import ProjectConfig
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.events import EventBus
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
