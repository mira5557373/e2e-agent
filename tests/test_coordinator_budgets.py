"""Tests for BudgetLedger token/wall-time tracking and cap checks."""

import time

from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.types import BudgetConfig, BudgetUsage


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

    def test_tokens_limit(self):
        cfg = BudgetConfig(tokens_per_job=250_000)
        ledger = BudgetLedger(cfg)
        assert ledger.tokens_limit == 250_000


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


class TestSubagentAllocation:
    def test_explorer_allocation(self):
        cfg = BudgetConfig(tokens_per_job=100_000)
        ledger = BudgetLedger(cfg)
        assert ledger.subagent_allocation("explorer") == 20_000

    def test_author_allocation(self):
        cfg = BudgetConfig(tokens_per_job=100_000)
        ledger = BudgetLedger(cfg)
        assert ledger.subagent_allocation("author") == 35_000

    def test_debugger_allocation(self):
        cfg = BudgetConfig(tokens_per_job=100_000)
        ledger = BudgetLedger(cfg)
        assert ledger.subagent_allocation("debugger") == 45_000

    def test_unknown_subagent_allocation(self):
        ledger = BudgetLedger(BudgetConfig())
        assert ledger.subagent_allocation("unknown") == 0

    def test_subagent_exhausted(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("explorer", 200)
        assert ledger.subagent_exhausted("explorer")

    def test_subagent_not_exhausted(self):
        cfg = BudgetConfig(tokens_per_job=1000)
        ledger = BudgetLedger(cfg)
        ledger.record_tokens("explorer", 100)
        assert not ledger.subagent_exhausted("explorer")


class TestIterationTracking:
    def test_record_iteration(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_iteration("flow-1")
        assert ledger.flow_iterations("flow-1") == 1

    def test_record_iteration_accumulates(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-1")
        assert ledger.flow_iterations("flow-1") == 3

    def test_flow_iterations_unknown(self):
        ledger = BudgetLedger(BudgetConfig())
        assert ledger.flow_iterations("unknown") == 0

    def test_flow_iterations_exhausted(self):
        cfg = BudgetConfig(iterations_per_flow=3)
        ledger = BudgetLedger(cfg)
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-1")
        assert ledger.flow_iterations_exhausted("flow-1")

    def test_flow_iterations_not_exhausted(self):
        cfg = BudgetConfig(iterations_per_flow=8)
        ledger = BudgetLedger(cfg)
        ledger.record_iteration("flow-1")
        assert not ledger.flow_iterations_exhausted("flow-1")

    def test_multiple_flows(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-2")
        ledger.record_iteration("flow-2")
        assert ledger.flow_iterations("flow-1") == 1
        assert ledger.flow_iterations("flow-2") == 2


class TestSummary:
    def test_empty_summary(self):
        ledger = BudgetLedger(BudgetConfig())
        summary = ledger.summary()
        assert isinstance(summary, BudgetUsage)
        assert summary.tokens == {}
        assert summary.usd == {}
        assert summary.wall_seconds >= 0.0
        assert summary.iterations == 0

    def test_summary_with_usage(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_tokens("explorer", 100)
        ledger.record_tokens("author", 200)
        ledger.record_iteration("flow-1")
        ledger.record_iteration("flow-2")
        summary = ledger.summary()
        assert summary.tokens == {"explorer": 100, "author": 200}
        assert summary.iterations == 2
        assert summary.wall_seconds >= 0.0

    def test_summary_usd_placeholder(self):
        ledger = BudgetLedger(BudgetConfig())
        ledger.record_tokens("explorer", 100)
        summary = ledger.summary()
        assert summary.usd == {"explorer": 0.0}
