"""Tests for run_one_flow dispatch logic."""

import pytest

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import AuthorConfig, AuthorResult, ValidationResult
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.dispatch import run_one_flow
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.enums import ErrorKind
from e2e_agent.events import EventBus, FlowAbandoned, FlowCompleted, FlowStarted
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
