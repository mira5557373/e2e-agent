"""Tests for BudgetLedger token/wall-time tracking and cap checks."""

import time

from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.types import BudgetConfig


class TestBudgetLedgerConstruction:
    def test_default_config(self):
        ledger = BudgetLedger(BudgetConfig())
        assert ledger.tokens_total == 0
        assert ledger.wall_seconds >= 0.0
        assert not ledger.exhausted_soft()
        assert not ledger.exhausted_hard()

    def test_custom_config(self):
        cfg = BudgetConfig(tokens_per_job=100_000, wall_time_min=5)
        ledger = BudgetLedger(cfg)
        assert ledger.tokens_total == 0


class TestTokenTracking:
    def test_record_tokens(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_tokens("explorer", 1000)
        assert ledger.tokens_total == 1000
        assert ledger.subagent_tokens("explorer") == 1000

    def test_record_tokens_multiple_subagents(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_tokens("explorer", 500)
        ledger.record_tokens("author", 1000)
        ledger.record_tokens("debugger", 2000)
        assert ledger.tokens_total == 3500
        assert ledger.subagent_tokens("explorer") == 500
        assert ledger.subagent_tokens("author") == 1000
        assert ledger.subagent_tokens("debugger") == 2000

    def test_record_tokens_accumulates(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_tokens("author", 100)
        ledger.record_tokens("author", 200)
        assert ledger.subagent_tokens("author") == 300

    def test_subagent_tokens_unknown(self):
        ledger = BudgetLedger(BudgetConfig())
        assert ledger.subagent_tokens("unknown") == 0


class TestSoftCap:
    def test_not_exhausted_below_80pct(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("author", 799)
        assert not ledger.exhausted_soft()

    def test_exhausted_at_80pct(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("author", 800)
        assert ledger.exhausted_soft()

    def test_exhausted_above_80pct(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("author", 900)
        assert ledger.exhausted_soft()


class TestHardCap:
    def test_not_exhausted_below_100pct(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("author", 999)
        assert not ledger.exhausted_hard()

    def test_exhausted_at_100pct(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("author", 1000)
        assert ledger.exhausted_hard()

    def test_zero_wall_time_means_no_limit(self):
        cfg = BudgetConfig(tokens_per_job=1_000_000, wall_time_min=0)
        ledger = BudgetLedger(cfg)
        assert not ledger.exhausted_hard()

    def test_not_exhausted_wall_time_within_budget(self):
        cfg = BudgetConfig(tokens_per_job=1_000_000, wall_time_min=30)
        ledger = BudgetLedger(cfg)
        assert not ledger.exhausted_hard()


class TestWallTime:
    def test_wall_seconds_increases(self):
        ledger = BudgetLedger(BudgetConfig())
        t1 = ledger.wall_seconds
        time.sleep(0.01)
        t2 = ledger.wall_seconds
        assert t2 > t1

    def test_wall_limit_seconds(self):
        cfg = BudgetConfig(wall_time_min=10)
        ledger = BudgetLedger(cfg)
        assert ledger.wall_limit_s == 600.0
