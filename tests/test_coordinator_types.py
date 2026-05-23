"""Tests for Coordinator type construction and defaults."""

from e2e_agent.coordinator.types import CoordinatorConfig, JobResult
from e2e_agent.enums import SelectorStrategy
from e2e_agent.types import BudgetConfig, BudgetUsage, RunReport


def test_coordinator_config_defaults():
    cfg = CoordinatorConfig(
        project_root="/app",
        test_dir="tests",
        base_url="http://localhost:3000",
    )
    assert cfg.project_root == "/app"
    assert cfg.test_dir == "tests"
    assert cfg.base_url == "http://localhost:3000"
    assert cfg.selector_strategy == SelectorStrategy.ROLE_TEXT_THEN_TESTID
    assert cfg.viewports == []
    assert cfg.concurrency == 1
    assert cfg.on_soft_overrun == "stop"
    assert cfg.force_overwrite is False
    assert isinstance(cfg.budgets, BudgetConfig)
    assert cfg.auth_roles == []


def test_coordinator_config_custom():
    cfg = CoordinatorConfig(
        project_root="/custom",
        test_dir="e2e",
        base_url="http://localhost:8080",
        concurrency=3,
        on_soft_overrun="continue_with_topup",
        force_overwrite=True,
    )
    assert cfg.concurrency == 3
    assert cfg.on_soft_overrun == "continue_with_topup"
    assert cfg.force_overwrite is True


def test_coordinator_config_budget_override():
    budgets = BudgetConfig(tokens_per_job=100_000, wall_time_min=10)
    cfg = CoordinatorConfig(
        project_root="/app",
        test_dir="tests",
        base_url="http://localhost:3000",
        budgets=budgets,
    )
    assert cfg.budgets.tokens_per_job == 100_000
    assert cfg.budgets.wall_time_min == 10


def test_job_result_success():
    result = JobResult(
        job_id="job-001",
        status="success",
        results=[],
        budget=BudgetUsage(tokens={}, usd={}, wall_seconds=10.0, iterations=0),
        flows_discovered=5,
        flows_completed=5,
        flows_abandoned=0,
        flows_cancelled=0,
        duration_ms=10000,
    )
    assert result.status == "success"
    assert result.flows_discovered == 5
    assert result.flows_completed == 5


def test_job_result_partial():
    result = JobResult(
        job_id="job-002",
        status="partial",
        results=[],
        budget=BudgetUsage(tokens={}, usd={}, wall_seconds=5.0, iterations=3),
        flows_discovered=10,
        flows_completed=7,
        flows_abandoned=2,
        flows_cancelled=1,
        duration_ms=5000,
    )
    assert result.status == "partial"
    assert result.flows_abandoned == 2
    assert result.flows_cancelled == 1


def test_job_result_failed():
    result = JobResult(
        job_id="job-003",
        status="failed",
        results=[],
        budget=BudgetUsage(tokens={}, usd={}, wall_seconds=1.0, iterations=0),
        flows_discovered=0,
        flows_completed=0,
        flows_abandoned=0,
        flows_cancelled=0,
        duration_ms=1000,
    )
    assert result.status == "failed"
