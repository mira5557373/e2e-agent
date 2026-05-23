"""Tests for Coordinator lifecycle events and CoordinatorError."""

from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    FlowAbandoned,
    FlowCancelled,
    FlowCompleted,
    FlowStarted,
)
from e2e_agent.exceptions import CoordinatorError, E2eAgentError


class TestFlowStarted:
    def test_construction(self):
        e = FlowStarted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="flow-1",
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            flow_title="Login flow",
            priority="p0",
            mode="new",
        )
        assert e.flow_title == "Login flow"
        assert e.priority == "p0"
        assert e.mode == "new"

    def test_defaults(self):
        e = FlowStarted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="flow-1",
            subagent="coordinator",
            timestamp=0.0,
            level="info",
        )
        assert e.flow_title == ""
        assert e.priority == ""
        assert e.mode == "new"


class TestFlowCompleted:
    def test_green(self):
        e = FlowCompleted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="flow-1",
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            status="green",
            iterations=3,
            duration_ms=5000,
        )
        assert e.status == "green"
        assert e.iterations == 3
        assert e.duration_ms == 5000

    def test_abandoned(self):
        e = FlowCompleted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="flow-1",
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            status="abandoned",
            iterations=8,
            duration_ms=30000,
        )
        assert e.status == "abandoned"


class TestFlowAbandoned:
    def test_file_conflict(self):
        e = FlowAbandoned(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="flow-1",
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            reason="file_conflict",
        )
        assert e.reason == "file_conflict"

    def test_compile_error(self):
        e = FlowAbandoned(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="flow-1",
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            reason="compile_error",
        )
        assert e.reason == "compile_error"


class TestFlowCancelled:
    def test_user_cancelled(self):
        e = FlowCancelled(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="flow-1",
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            reason="user_cancelled",
        )
        assert e.reason == "user_cancelled"

    def test_budget_exhausted(self):
        e = FlowCancelled(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="flow-1",
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            reason="budget_exhausted",
        )
        assert e.reason == "budget_exhausted"


class TestBudgetWarning:
    def test_construction(self):
        e = BudgetWarning(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            tokens_used=400_000,
            tokens_limit=500_000,
            wall_seconds=600.0,
            wall_limit_s=1800.0,
        )
        assert e.tokens_used == 400_000
        assert e.tokens_limit == 500_000
        assert e.wall_seconds == 600.0
        assert e.wall_limit_s == 1800.0


class TestBudgetExhausted:
    def test_tokens(self):
        e = BudgetExhausted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="error",
            tokens_used=500_000,
            tokens_limit=500_000,
            wall_seconds=300.0,
            wall_limit_s=1800.0,
            reason="tokens",
        )
        assert e.reason == "tokens"

    def test_wall_time(self):
        e = BudgetExhausted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="error",
            tokens_used=100_000,
            tokens_limit=500_000,
            wall_seconds=1800.0,
            wall_limit_s=1800.0,
            reason="wall_time",
        )
        assert e.reason == "wall_time"


class TestEventBusEmission:
    def test_flow_started_emission(self, bus):
        captured = []
        bus.subscribe(captured.append)
        bus.emit(
            FlowStarted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id="f-1",
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                flow_title="Test",
                priority="p0",
                mode="new",
            )
        )
        assert len(captured) == 1
        assert isinstance(captured[0], FlowStarted)
        assert captured[0].flow_title == "Test"

    def test_flow_completed_emission(self, bus):
        captured = []
        bus.subscribe(captured.append)
        bus.emit(
            FlowCompleted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id="f-1",
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                status="green",
                iterations=2,
                duration_ms=3000,
            )
        )
        assert len(captured) == 1
        assert isinstance(captured[0], FlowCompleted)

    def test_budget_exhausted_emission(self, bus):
        captured = []
        bus.subscribe(captured.append)
        bus.emit(
            BudgetExhausted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="error",
                tokens_used=500_000,
                tokens_limit=500_000,
                wall_seconds=100.0,
                wall_limit_s=1800.0,
                reason="tokens",
            )
        )
        assert len(captured) == 1
        assert isinstance(captured[0], BudgetExhausted)


class TestCoordinatorError:
    def test_is_e2e_agent_error(self):
        err = CoordinatorError("test error")
        assert isinstance(err, E2eAgentError)
        assert str(err) == "test error"

    def test_raise_and_catch(self):
        try:
            raise CoordinatorError("coordinator failed")
        except E2eAgentError as e:
            assert "coordinator failed" in str(e)
