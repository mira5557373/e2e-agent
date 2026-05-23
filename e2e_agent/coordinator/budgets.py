"""BudgetLedger: mutable per-job usage tracker (spec section 4.6)."""

from __future__ import annotations

import time

from e2e_agent.types import BudgetConfig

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
