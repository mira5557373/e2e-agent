"""Integration tests for RunContext lifecycle with real components."""

from __future__ import annotations

import asyncio

import pytest

from e2e_agent.checkpoint import NullCheckpointWriter
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    ChoiceRequested,
    ChoiceResolved,
    ConfirmationRequired,
    Event,
)
from e2e_agent.human.manager import ChoiceManager
from e2e_agent.run_context import build_run_context
from e2e_agent.types import JobSpec


class TestBuildRunContext:
    """build_run_context wires all components from ProjectConfig."""

    def test_creates_valid_context(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        job = JobSpec(job_id="ctx-001", mode="run", prompt=None, scope=[], target_paths=[])
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
        )
        assert ctx.job_id == "ctx-001"
        assert ctx.job is job
        assert ctx.config is project_config
        assert ctx.store is knowledge_store
        assert ctx.bus is bus
        assert ctx.cancelled is False
        assert ctx.force_rerun is False
        assert isinstance(ctx.checkpoint, NullCheckpointWriter)

    def test_budgets_from_config(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        job = JobSpec(job_id="ctx-002", mode="run", prompt=None, scope=[], target_paths=[])
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
        )
        assert isinstance(ctx.budgets, BudgetLedger)
        assert ctx.budgets.tokens_total == 0

    def test_force_rerun_from_job(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        job = JobSpec(
            job_id="ctx-003",
            mode="run",
            prompt=None,
            scope=[],
            target_paths=[],
            force_rerun=True,
        )
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
        )
        assert ctx.force_rerun is True

    def test_concurrency_from_config(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        job = JobSpec(job_id="ctx-004", mode="run", prompt=None, scope=[], target_paths=[])
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
        )
        assert ctx.concurrency == project_config.budgets.concurrency


class TestRunContextCancellation:
    """RunContext cancellation and counter tracking."""

    def test_request_cancel(self, run_context):
        assert run_context.cancelled is False
        run_context.request_cancel()
        assert run_context.cancelled is True

    def test_record_counters(self, run_context):
        run_context.record_discovered(5)
        run_context.record_cancelled()
        run_context.record_cancelled()
        run_context.record_abandoned()

        result = run_context.build_result()
        assert result.flows_discovered == 5
        assert result.flows_cancelled == 2
        assert result.flows_abandoned == 1

    def test_build_result_success_when_clean(self, run_context):
        """No failures or cancellations yields status=success."""
        result = run_context.build_result()
        assert result.status == "success"

    def test_build_result_failed_when_abandoned_no_results(self, run_context):
        """Abandoned flows with no completed results yields status=failed."""
        run_context.record_discovered(1)
        run_context.record_abandoned()
        result = run_context.build_result()
        assert result.status == "failed"

    def test_build_result_failed_when_cancelled_no_results(self, run_context):
        """Cancelled flows with no completed results yields status=failed."""
        run_context.record_discovered(2)
        run_context.record_cancelled()
        result = run_context.build_result()
        assert result.status == "failed"

    def test_build_result_partial_when_mixed(self, run_context):
        """Cancelled flows with some completed results yields status=partial."""
        from e2e_agent.types import BudgetUsage, RunArtifacts, RunReport

        run_context.record_discovered(3)
        run_context.record_cancelled()
        run_context.results.append(
            RunReport(
                flow_id="f1",
                test_id="t1",
                status="green",
                iterations=1,
                flake_runs_passed=3,
                duration_ms=500,
                playwright_version="1.40.0",
                final_path="tests/f1.spec.ts",
                failure=None,
                artifacts=RunArtifacts(
                    trace_zip_url=None,
                    video_url=None,
                    html_report_url=None,
                    screenshots=[],
                    har_url=None,
                    raw_logs_url=None,
                ),
                cost=BudgetUsage(tokens={}, usd={}, wall_seconds=0.5, iterations=1),
                diff_vs_prior_green=None,
            )
        )
        result = run_context.build_result()
        assert result.status == "partial"
        assert result.flows_completed == 1
        assert result.flows_cancelled == 1

    def test_build_result_duration_is_positive(self, run_context):
        """duration_ms should be non-negative (wall time since construction)."""
        result = run_context.build_result()
        assert result.duration_ms >= 0


class TestRunContextSoftOverrun:
    """confirm_overrun_or_stop emits correct events per policy."""

    @pytest.mark.asyncio
    async def test_stop_policy_cancels(self, run_context):
        run_context.on_soft_overrun = "stop"
        captured: list[Event] = []
        run_context.bus.subscribe(captured.append)

        await run_context.confirm_overrun_or_stop()

        assert run_context.cancelled is True
        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(exhausted) == 1

    @pytest.mark.asyncio
    async def test_continue_unbounded_warns(self, run_context):
        run_context.on_soft_overrun = "continue_unbounded"
        captured: list[Event] = []
        run_context.bus.subscribe(captured.append)

        await run_context.confirm_overrun_or_stop()

        assert run_context.cancelled is False
        warnings = [e for e in captured if isinstance(e, BudgetWarning)]
        assert len(warnings) == 1

    @pytest.mark.asyncio
    async def test_continue_with_topup_falls_back_to_cancel(self, run_context):
        run_context.on_soft_overrun = "continue_with_topup"
        captured: list[Event] = []
        run_context.bus.subscribe(captured.append)

        await run_context.confirm_overrun_or_stop()

        assert run_context.cancelled is True
        confirmations = [e for e in captured if isinstance(e, ConfirmationRequired)]
        assert len(confirmations) == 1


class TestRunContextChoiceManager:
    def test_choice_manager_defaults_to_none(self, run_context):
        assert run_context.choice_manager is None

    def test_choice_manager_can_be_set(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        job = JobSpec(job_id="ctx-cm", mode="run", prompt=None, scope=[], target_paths=[])
        mgr = ChoiceManager(bus)
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
            choice_manager=mgr,
        )
        assert ctx.choice_manager is mgr


class TestConfirmOverrunWithChoiceManager:
    @pytest.mark.asyncio
    async def test_topup_with_manager_continue(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        """When user selects 'continue', run_context is NOT cancelled."""
        mgr = ChoiceManager(bus)
        job = JobSpec(job_id="ctx-topup-c", mode="run", prompt=None, scope=[], target_paths=[])
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
            on_soft_overrun="continue_with_topup",
            choice_manager=mgr,
        )

        events: list = []
        bus.subscribe(events.append)

        async def respond_continue():
            await asyncio.sleep(0.01)
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            mgr.submit_response(req[0].choice_id, "continue")

        task = asyncio.create_task(respond_continue())
        await ctx.confirm_overrun_or_stop()
        await task

        assert ctx.cancelled is False
        resolved = [e for e in events if isinstance(e, ChoiceResolved)]
        assert len(resolved) == 1
        assert resolved[0].selected == "continue"

    @pytest.mark.asyncio
    async def test_topup_with_manager_stop(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        """When user selects 'stop', run_context IS cancelled."""
        mgr = ChoiceManager(bus)
        job = JobSpec(job_id="ctx-topup-s", mode="run", prompt=None, scope=[], target_paths=[])
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
            on_soft_overrun="continue_with_topup",
            choice_manager=mgr,
        )

        events: list = []
        bus.subscribe(events.append)

        async def respond_stop():
            await asyncio.sleep(0.01)
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            mgr.submit_response(req[0].choice_id, "stop")

        task = asyncio.create_task(respond_stop())
        await ctx.confirm_overrun_or_stop()
        await task

        assert ctx.cancelled is True

    @pytest.mark.asyncio
    async def test_topup_without_manager_falls_back_to_cancel(self, run_context):
        """Without ChoiceManager, continue_with_topup still cancels (backward compat)."""
        run_context.on_soft_overrun = "continue_with_topup"
        captured: list[Event] = []
        run_context.bus.subscribe(captured.append)

        await run_context.confirm_overrun_or_stop()

        assert run_context.cancelled is True
        confirmations = [e for e in captured if isinstance(e, ConfirmationRequired)]
        assert len(confirmations) == 1
