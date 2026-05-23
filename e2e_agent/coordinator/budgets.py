"""BudgetLedger: mutable per-job usage tracker (spec section 4.6)."""

from __future__ import annotations

import time

from e2e_agent.types import BudgetConfig, BudgetUsage

SOFT_CAP_PCT = 0.80

SUBAGENT_ALLOCATION = {
    "explorer": 0.20,
    "author": 0.35,
    "debugger": 0.45,
}


class BudgetLedger:
    """Tracks token, wall-time, and iteration usage with soft/hard cap checks."""

    def __init__(self, config: BudgetConfig) -> None:
        self._config = config
        self._tokens: dict[str, int] = {}
        self._iterations: dict[str, int] = {}
        self._start_time = time.monotonic()

    @property
    def tokens_total(self) -> int:
        return sum(self._tokens.values())

    @property
    def wall_seconds(self) -> float:
        return time.monotonic() - self._start_time

    @property
    def wall_limit_s(self) -> float:
        return self._config.wall_time_min * 60.0

    @property
    def tokens_limit(self) -> int:
        return self._config.tokens_per_job

    def record_tokens(self, subagent: str, tokens: int) -> None:
        self._tokens[subagent] = self._tokens.get(subagent, 0) + tokens

    def subagent_tokens(self, subagent: str) -> int:
        return self._tokens.get(subagent, 0)

    def exhausted_soft(self) -> bool:
        return self.tokens_total >= int(self._config.tokens_per_job * SOFT_CAP_PCT)

    def exhausted_hard(self) -> bool:
        if self.tokens_total >= self._config.tokens_per_job:
            return True
        return self.wall_limit_s > 0 and self.wall_seconds >= self.wall_limit_s

    # --- Per-subagent allocation ---

    def subagent_allocation(self, subagent: str) -> int:
        ratio = SUBAGENT_ALLOCATION.get(subagent, 0.0)
        return int(self._config.tokens_per_job * ratio)

    def subagent_exhausted(self, subagent: str) -> bool:
        return self.subagent_tokens(subagent) >= self.subagent_allocation(subagent)

    # --- Iteration tracking ---

    def record_iteration(self, flow_id: str) -> None:
        self._iterations[flow_id] = self._iterations.get(flow_id, 0) + 1

    def flow_iterations(self, flow_id: str) -> int:
        return self._iterations.get(flow_id, 0)

    def flow_iterations_exhausted(self, flow_id: str) -> bool:
        return self.flow_iterations(flow_id) >= self._config.iterations_per_flow

    # --- Summary ---

    def summary(self) -> BudgetUsage:
        return BudgetUsage(
            tokens=dict(self._tokens),
            usd={k: 0.0 for k in self._tokens},
            wall_seconds=self.wall_seconds,
            iterations=sum(self._iterations.values()),
        )
