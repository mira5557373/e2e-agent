"""Tests for RunContext, ConfirmationRequired, and related components."""

from pathlib import Path

import pytest

from e2e_agent.checkpoint import NullCheckpointWriter
from e2e_agent.config import ProjectConfig, default_config_dict
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.events import BudgetExhausted, BudgetWarning, ConfirmationRequired, EventBus
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import NetworkPolicy, PathPolicy
from e2e_agent.run_context import RunContext
from e2e_agent.types import BudgetConfig, JobSpec


class TestConfirmationRequired:
    def test_default_fields(self):
        evt = ConfirmationRequired(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
        )
        assert evt.prompt == ""
        assert evt.options == ["stop", "continue"]
        assert evt.default == "stop"
        assert evt.timeout_ms == 30_000

    def test_custom_fields(self):
        evt = ConfirmationRequired(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            prompt="Budget exceeded. Continue?",
            options=["stop", "continue", "topup"],
            default="continue",
            timeout_ms=60_000,
        )
        assert evt.prompt == "Budget exceeded. Continue?"
        assert evt.options == ["stop", "continue", "topup"]
        assert evt.default == "continue"
        assert evt.timeout_ms == 60_000

    def test_emitted_through_bus(self, bus: EventBus):
        captured = []
        bus.subscribe(lambda e: captured.append(e))

        bus.emit(
            ConfirmationRequired(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="warn",
                prompt="Continue?",
            )
        )

        assert len(captured) == 1
        assert isinstance(captured[0], ConfirmationRequired)
        assert captured[0].prompt == "Continue?"
        assert captured[0].job_id == "job_test"


def _make_job(job_id: str = "test-job-001") -> JobSpec:
    return JobSpec(
        job_id=job_id,
        mode="run",
        prompt=None,
        scope=[],
        target_paths=[],
    )


def _make_config(project_root: Path) -> ProjectConfig:
    data = default_config_dict()
    data["project_root"] = str(project_root)
    return ProjectConfig.model_validate(data)


def _make_ctx(
    tmp_project: Path,
    bus: EventBus,
    knowledge_store: KnowledgeStore,
    path_policy: PathPolicy,
    network_policy: NetworkPolicy,
    *,
    on_soft_overrun: str = "stop",
    force_rerun: bool = False,
) -> RunContext:
    config = _make_config(tmp_project)
    job = _make_job()
    return RunContext(
        job_id=job.job_id,
        job=job,
        config=config,
        store=knowledge_store,
        bus=bus,
        budgets=BudgetLedger(BudgetConfig()),
        concurrency=1,
        force_rerun=force_rerun,
        checkpoint=NullCheckpointWriter(),
        path_policy=path_policy,
        network_policy=network_policy,
        on_soft_overrun=on_soft_overrun,
    )


class TestRunContextConstruction:
    def test_required_fields(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        assert ctx.job_id == "test-job-001"
        assert ctx.job.mode == "run"
        assert isinstance(ctx.config, ProjectConfig)
        assert isinstance(ctx.budgets, BudgetLedger)
        assert ctx.concurrency == 1
        assert ctx.force_rerun is False
        assert isinstance(ctx.checkpoint, NullCheckpointWriter)
        assert ctx.on_soft_overrun == "stop"

    def test_default_mutable_state(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        assert ctx.cancelled is False
        assert ctx.results == []

    def test_results_list_is_independent(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx1 = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx2 = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx1.results.append(None)  # type: ignore[arg-type]
        assert ctx2.results == []


class TestRunContextCancellation:
    def test_request_cancel_sets_flag(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        assert ctx.cancelled is False
        ctx.request_cancel()
        assert ctx.cancelled is True

    def test_request_cancel_idempotent(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.request_cancel()
        ctx.request_cancel()
        assert ctx.cancelled is True


class TestRunContextRecordHelpers:
    def test_record_discovered(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.record_discovered(5)
        assert ctx._flows_discovered == 5
        ctx.record_discovered(3)
        assert ctx._flows_discovered == 8

    def test_record_cancelled(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.record_cancelled()
        ctx.record_cancelled()
        assert ctx._flows_cancelled == 2

    def test_record_abandoned(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(tmp_project, bus, knowledge_store, path_policy, network_policy)
        ctx.record_abandoned()
        assert ctx._flows_abandoned == 1


class TestConfirmOverrunStop:
    @pytest.mark.asyncio
    async def test_stop_cancels_context(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="stop",
        )
        await ctx.confirm_overrun_or_stop()
        assert ctx.cancelled is True

    @pytest.mark.asyncio
    async def test_stop_emits_budget_exhausted(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        captured = []
        bus.subscribe(lambda e: captured.append(e))

        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="stop",
        )
        await ctx.confirm_overrun_or_stop()

        exhausted = [e for e in captured if isinstance(e, BudgetExhausted)]
        assert len(exhausted) == 1
        assert exhausted[0].reason == "soft_cap"
        assert exhausted[0].tokens_limit == 500_000


class TestConfirmOverrunContinueUnbounded:
    @pytest.mark.asyncio
    async def test_does_not_cancel(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="continue_unbounded",
        )
        await ctx.confirm_overrun_or_stop()
        assert ctx.cancelled is False

    @pytest.mark.asyncio
    async def test_emits_budget_warning(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        captured = []
        bus.subscribe(lambda e: captured.append(e))

        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="continue_unbounded",
        )
        await ctx.confirm_overrun_or_stop()

        warnings = [e for e in captured if isinstance(e, BudgetWarning)]
        assert len(warnings) == 1
        assert warnings[0].tokens_limit == 500_000


class TestConfirmOverrunContinueWithTopup:
    @pytest.mark.asyncio
    async def test_emits_confirmation_required(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        captured = []
        bus.subscribe(lambda e: captured.append(e))

        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="continue_with_topup",
        )
        await ctx.confirm_overrun_or_stop()

        confirmations = [e for e in captured if isinstance(e, ConfirmationRequired)]
        assert len(confirmations) == 1
        assert "budget" in confirmations[0].prompt.lower() or "continue" in confirmations[0].prompt.lower()
        assert "stop" in confirmations[0].options
        assert "continue" in confirmations[0].options

    @pytest.mark.asyncio
    async def test_cancels_when_no_interactive_handler(
        self,
        tmp_project: Path,
        bus: EventBus,
        knowledge_store: KnowledgeStore,
        path_policy: PathPolicy,
        network_policy: NetworkPolicy,
    ):
        """P1: no interactive handler, so continue_with_topup falls back to cancel."""
        ctx = _make_ctx(
            tmp_project,
            bus,
            knowledge_store,
            path_policy,
            network_policy,
            on_soft_overrun="continue_with_topup",
        )
        await ctx.confirm_overrun_or_stop()
        assert ctx.cancelled is True
