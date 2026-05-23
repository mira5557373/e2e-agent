"""Tests for run_one_flow dispatch logic."""

import asyncio

import pytest

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import AuthorConfig, AuthorResult, ValidationResult
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.dispatch import run_one_flow
from e2e_agent.coordinator.parallel import dispatch_parallel
from e2e_agent.coordinator.queue import FlowQueue
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, DebuggerResult, RunResult
from e2e_agent.enums import ErrorKind
from e2e_agent.events import (
    BudgetWarning,
    ChoiceRequested,
    EventBus,
    FlowAbandoned,
    FlowCompleted,
    FlowStarted,
)
from e2e_agent.human.manager import ChoiceManager
from e2e_agent.types import BudgetConfig, FlowSpec


def _make_flow(flow_id: str = "flow-1") -> FlowSpec:
    return FlowSpec(
        id=flow_id,
        title="Login flow",
        start_url="http://localhost:3000/login",
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=["visible login form"],
        related_routes=["/login"],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )


def _make_author(*, ok: bool = True, error: str | None = None) -> AuthorSession:
    async def validator() -> ValidationResult:
        return ValidationResult(typecheck_ok=True, lint_ok=True)

    session = AuthorSession(
        config=AuthorConfig(test_dir="tests", base_url="http://localhost:3000"),
        bus=EventBus(job_id="test"),
        validator=validator if ok else None,
        path_exists=lambda p: False,
    )
    if not ok:

        async def failing_author_flow(flow, **kwargs):
            return AuthorResult(
                ok=False,
                error=error or "unknown",
                error_kind=ErrorKind.FORBIDDEN if error == "file_conflict" else ErrorKind.UNKNOWN,
            )

        session.author_flow = failing_author_flow  # type: ignore[assignment]
    return session


def _make_debugger(*, status: str = "green") -> DebuggerSession:
    async def runner(path: str, content: str) -> RunResult:
        if status == "green":
            return RunResult(
                exit_code=0, stdout="1 passed", stderr="", duration_ms=1000, status="passed"
            )
        return RunResult(
            exit_code=1, stdout="", stderr="locator not found", duration_ms=2000, status="failed"
        )

    return DebuggerSession(
        config=DebuggerConfig(max_iterations=2, flake_runs=1),
        bus=EventBus(job_id="test"),
        runner=runner,
    )


@pytest.fixture
def dispatch_bus(redactor):
    return EventBus(job_id="dispatch-test", redactor=redactor)


@pytest.fixture
def ledger():
    return BudgetLedger(BudgetConfig())


class TestRunOneFlowHappyPath:
    @pytest.mark.asyncio
    async def test_green_flow(self, dispatch_bus, ledger):
        flow = _make_flow()
        author = _make_author(ok=True)
        debugger = _make_debugger(status="green")

        report, outcome = await run_one_flow(
            flow,
            author=author,
            debugger=debugger,
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
        )
        assert outcome == "completed"
        assert report is not None
        assert report.status == "green"
        assert report.flow_id == "flow-1"

    @pytest.mark.asyncio
    async def test_emits_flow_started(self, dispatch_bus, ledger):
        captured = []
        dispatch_bus.subscribe(lambda e: captured.append(e))
        flow = _make_flow()

        await run_one_flow(
            flow,
            author=_make_author(),
            debugger=_make_debugger(),
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
        )
        started = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(started) == 1
        assert started[0].flow_title == "Login flow"
        assert started[0].priority == "p0"

    @pytest.mark.asyncio
    async def test_emits_flow_completed(self, dispatch_bus, ledger):
        captured = []
        dispatch_bus.subscribe(lambda e: captured.append(e))
        flow = _make_flow()

        await run_one_flow(
            flow,
            author=_make_author(),
            debugger=_make_debugger(),
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
        )
        completed = [e for e in captured if isinstance(e, FlowCompleted)]
        assert len(completed) == 1
        assert completed[0].status == "green"


class TestRunOneFlowAuthorFailure:
    @pytest.mark.asyncio
    async def test_file_conflict_abandons(self, dispatch_bus, ledger):
        flow = _make_flow()
        author = _make_author(ok=False, error="file_conflict")
        debugger = _make_debugger()

        report, outcome = await run_one_flow(
            flow,
            author=author,
            debugger=debugger,
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
        )
        assert outcome == "abandoned"
        assert report is None

    @pytest.mark.asyncio
    async def test_file_conflict_emits_abandoned(self, dispatch_bus, ledger):
        captured = []
        dispatch_bus.subscribe(lambda e: captured.append(e))
        flow = _make_flow()

        await run_one_flow(
            flow,
            author=_make_author(ok=False, error="file_conflict"),
            debugger=_make_debugger(),
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
        )
        abandoned = [e for e in captured if isinstance(e, FlowAbandoned)]
        assert len(abandoned) == 1
        assert abandoned[0].reason == "file_conflict"


class TestRunOneFlowDebuggerOutcomes:
    @pytest.mark.asyncio
    async def test_debugger_red(self, dispatch_bus, ledger):
        flow = _make_flow()
        report, outcome = await run_one_flow(
            flow,
            author=_make_author(),
            debugger=_make_debugger(status="red"),
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
        )
        assert outcome == "completed"
        assert report is not None
        assert report.status in ("red", "abandoned")


class TestCompileErrorBounceBack:
    @pytest.mark.asyncio
    async def test_retry_succeeds_on_second_attempt(self, dispatch_bus, ledger):
        """Author fails with compile_error first, succeeds on retry."""
        flow = _make_flow()
        call_count = 0

        async def validator() -> ValidationResult:
            return ValidationResult(typecheck_ok=True, lint_ok=True)

        author = AuthorSession(
            config=AuthorConfig(test_dir="tests", base_url="http://localhost:3000"),
            bus=EventBus(job_id="test"),
            validator=validator,
            path_exists=lambda p: False,
        )
        original = author.author_flow

        async def flaky_author(flow_arg, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return AuthorResult(
                    ok=False,
                    error="compile_error",
                    error_kind=ErrorKind.UNKNOWN,
                    validation_attempts=3,
                )
            return await original(flow_arg, **kwargs)

        author.author_flow = flaky_author  # type: ignore[assignment]

        report, outcome = await run_one_flow(
            flow,
            author=author,
            debugger=_make_debugger(),
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
        )
        assert call_count == 2
        assert outcome == "completed"
        assert report is not None

    @pytest.mark.asyncio
    async def test_retry_fails_both_times(self, dispatch_bus, ledger):
        """Author fails compile_error on both attempts -> abandoned."""
        flow = _make_flow()
        author = _make_author(ok=False, error="compile_error")

        report, outcome = await run_one_flow(
            flow,
            author=author,
            debugger=_make_debugger(),
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
        )
        assert outcome == "abandoned"
        assert report is None

    @pytest.mark.asyncio
    async def test_no_retry_for_file_conflict(self, dispatch_bus, ledger):
        """file_conflict is not retried."""
        flow = _make_flow()
        call_count = 0

        async def counting_author(flow_arg, **kwargs):
            nonlocal call_count
            call_count += 1
            return AuthorResult(ok=False, error="file_conflict", error_kind=ErrorKind.FORBIDDEN)

        author = _make_author()
        author.author_flow = counting_author  # type: ignore[assignment]

        report, outcome = await run_one_flow(
            flow,
            author=author,
            debugger=_make_debugger(),
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
        )
        assert call_count == 1
        assert outcome == "abandoned"

    @pytest.mark.asyncio
    async def test_no_retry_when_max_retries_zero(self, dispatch_bus, ledger):
        """max_compile_retries=0 disables bounce-back."""
        flow = _make_flow()
        call_count = 0

        async def counting_author(flow_arg, **kwargs):
            nonlocal call_count
            call_count += 1
            return AuthorResult(ok=False, error="compile_error", error_kind=ErrorKind.UNKNOWN)

        author = _make_author()
        author.author_flow = counting_author  # type: ignore[assignment]

        report, outcome = await run_one_flow(
            flow,
            author=author,
            debugger=_make_debugger(),
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
            max_compile_retries=0,
        )
        assert call_count == 1
        assert outcome == "abandoned"


class TestDebuggerCompileErrorSafety:
    @pytest.mark.asyncio
    async def test_debugger_compile_error_abandons(self, dispatch_bus, ledger):
        """If Debugger returns compile_error=True, flow is abandoned."""
        flow = _make_flow()
        author = _make_author(ok=True)

        async def compile_error_runner(path: str, content: str) -> RunResult:
            return RunResult(exit_code=0, stdout="", stderr="", duration_ms=0, status="passed")

        debugger = DebuggerSession(
            config=DebuggerConfig(max_iterations=2, flake_runs=1),
            bus=EventBus(job_id="test"),
            runner=compile_error_runner,
        )

        async def debug_with_compile_error(spec_path, spec_content, flow_id, **kwargs):
            return DebuggerResult(
                ok=False,
                status="abandoned",
                iterations=0,
                compile_error=True,
                abandon_reason="compile_error",
                duration_ms=0,
            )

        debugger.debug_flow = debug_with_compile_error  # type: ignore[assignment]

        report, outcome = await run_one_flow(
            flow,
            author=author,
            debugger=debugger,
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
        )
        assert outcome == "abandoned"
        assert report is None

    @pytest.mark.asyncio
    async def test_debugger_compile_error_emits_abandoned(self, dispatch_bus, ledger):
        captured = []
        dispatch_bus.subscribe(captured.append)
        flow = _make_flow()
        author = _make_author(ok=True)

        async def runner(p, c):
            return RunResult(exit_code=0, stdout="", stderr="", duration_ms=0, status="passed")

        debugger = DebuggerSession(
            config=DebuggerConfig(),
            bus=EventBus(job_id="test"),
            runner=runner,
        )

        async def debug_compile_err(spec_path, spec_content, flow_id, **kwargs):
            return DebuggerResult(
                ok=False,
                status="abandoned",
                iterations=0,
                compile_error=True,
                abandon_reason="compile_error",
                duration_ms=0,
            )

        debugger.debug_flow = debug_compile_err  # type: ignore[assignment]

        await run_one_flow(
            flow,
            author=author,
            debugger=debugger,
            bus=dispatch_bus,
            budgets=ledger,
            mode="run",
        )
        abandoned = [e for e in captured if isinstance(e, FlowAbandoned)]
        assert len(abandoned) == 1
        assert abandoned[0].reason == "compile_error"


class TestDispatchParallelWithChoiceManager:
    async def test_soft_overrun_topup_continue(self, dispatch_bus):
        """When user chooses 'continue', budget warning is emitted, flow is not cancelled."""
        mgr = ChoiceManager(dispatch_bus)
        events: list = []
        dispatch_bus.subscribe(events.append)

        budgets = BudgetConfig(tokens_per_job=100, usd_per_job_soft=0.01)
        ledger = BudgetLedger(budgets)
        ledger.record_tokens("author", 85)  # exceed soft cap (80%) but not hard cap (100)

        flow = FlowSpec(
            id="f1",
            title="Login",
            start_url="http://localhost:3000/login",
            role=None,
            priority="p0",
            prerequisites=[],
            required_data={},
            required_fixtures=[],
            must_assert=["visible login form"],
            related_routes=["/login"],
            related_files=[],
            estimated_tokens=1000,
            tags=[],
        )
        queue = FlowQueue(maxsize=2)
        await queue.put(flow)
        await queue.close()

        from unittest.mock import AsyncMock, create_autospec

        mock_author = create_autospec(AuthorSession, instance=True)
        mock_author.author_flow = AsyncMock(return_value=None)
        mock_debugger = create_autospec(DebuggerSession, instance=True)
        mock_debugger.debug_flow = AsyncMock(return_value=None)

        async def respond_continue():
            for _ in range(200):
                await asyncio.sleep(0.01)
                req = [e for e in events if isinstance(e, ChoiceRequested)]
                if req:
                    mgr.submit_response(req[0].choice_id, "continue")
                    return

        task = asyncio.create_task(respond_continue())

        results, abandoned, cancelled_count = await dispatch_parallel(
            queue,
            concurrency=1,
            build_author=lambda: mock_author,
            build_debugger=lambda: mock_debugger,
            bus=dispatch_bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="continue_with_topup",
            is_cancelled=lambda: False,
            set_cancelled=lambda: None,
            choice_manager=mgr,
        )

        await task
        # Flow was not cancelled — budget warning emitted instead of exhausted
        assert cancelled_count == 0
        warnings = [e for e in events if isinstance(e, BudgetWarning)]
        assert len(warnings) >= 1
