"""Tests for DebuggerResult -> RunReport conversion."""

from e2e_agent.coordinator.results import build_run_report
from e2e_agent.debugger.types import DebuggerResult
from e2e_agent.enums import FailureKind
from e2e_agent.types import BudgetUsage, ClassifiedFailure, FlowSpec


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
        must_assert=[],
        related_routes=[],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )


def _make_budget() -> BudgetUsage:
    return BudgetUsage(
        tokens={"author": 100, "debugger": 200}, usd={}, wall_seconds=5.0, iterations=2
    )


class TestBuildRunReport:
    def test_green_result(self):
        flow = _make_flow()
        result = DebuggerResult(
            ok=True,
            status="green",
            iterations=2,
            flake_runs_passed=3,
            final_content="test code",
            final_path="tests/login.spec.ts",
            duration_ms=5000,
        )
        report = build_run_report(flow, result, _make_budget())
        assert report.flow_id == "flow-1"
        assert report.status == "green"
        assert report.iterations == 2
        assert report.flake_runs_passed == 3
        assert report.final_path == "tests/login.spec.ts"
        assert report.duration_ms == 5000
        assert report.failure is None

    def test_red_result(self):
        flow = _make_flow()
        failure = ClassifiedFailure(
            kind=FailureKind.SELECTOR_NOT_FOUND,
            confidence=0.9,
            rationale="element not found",
            suggested_fix="selector_swap",
        )
        result = DebuggerResult(
            ok=False,
            status="red",
            iterations=8,
            final_content="code",
            final_path="tests/login.spec.ts",
            failure_summary=[failure],
            duration_ms=30000,
            abandon_reason="max_iterations_exhausted",
        )
        report = build_run_report(flow, result, _make_budget())
        assert report.status == "red"
        assert report.failure is not None
        assert len(report.failure.classes) == 1
        assert report.failure.classes[0].kind == FailureKind.SELECTOR_NOT_FOUND

    def test_flaky_result(self):
        flow = _make_flow()
        result = DebuggerResult(
            ok=False,
            status="flaky",
            iterations=3,
            flake_runs_passed=2,
            final_content="code",
            final_path="tests/login.spec.ts",
            duration_ms=10000,
        )
        report = build_run_report(flow, result, _make_budget())
        assert report.status == "flaky"
        assert report.flake_runs_passed == 2

    def test_abandoned_result(self):
        flow = _make_flow()
        result = DebuggerResult(
            ok=False,
            status="abandoned",
            iterations=5,
            abandon_reason="infinite_loop",
            duration_ms=20000,
        )
        report = build_run_report(flow, result, _make_budget())
        assert report.status == "abandoned"
        assert report.failure is None

    def test_test_id_deterministic(self):
        flow = _make_flow()
        result = DebuggerResult(
            ok=True,
            status="green",
            iterations=1,
            final_path="tests/login.spec.ts",
            duration_ms=1000,
        )
        r1 = build_run_report(flow, result, _make_budget())
        r2 = build_run_report(flow, result, _make_budget())
        assert r1.test_id == r2.test_id
        assert len(r1.test_id) == 16

    def test_test_id_varies_by_path(self):
        flow = _make_flow()
        r1_result = DebuggerResult(
            ok=True,
            status="green",
            iterations=1,
            final_path="tests/a.spec.ts",
            duration_ms=1000,
        )
        r2_result = DebuggerResult(
            ok=True,
            status="green",
            iterations=1,
            final_path="tests/b.spec.ts",
            duration_ms=1000,
        )
        r1 = build_run_report(flow, r1_result, _make_budget())
        r2 = build_run_report(flow, r2_result, _make_budget())
        assert r1.test_id != r2.test_id

    def test_budget_attached(self):
        flow = _make_flow()
        budget = _make_budget()
        result = DebuggerResult(ok=True, status="green", iterations=1, duration_ms=100)
        report = build_run_report(flow, result, budget)
        assert report.cost is budget

    def test_artifacts_empty(self):
        flow = _make_flow()
        result = DebuggerResult(ok=True, status="green", iterations=1, duration_ms=100)
        report = build_run_report(flow, result, _make_budget())
        assert report.artifacts.screenshots == []
        assert report.artifacts.trace_zip_url is None
