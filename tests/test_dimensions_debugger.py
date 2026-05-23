"""Tests for debugger dimension config and result fields."""

from e2e_agent.audit.types import A11yResult, A11yViolation, AuditSummary, VisualResult
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, DebuggerResult, RunResult
from e2e_agent.events import A11yReport, EventBus, VisualRegression

# --- DebuggerConfig dimension fields ---


def test_debugger_config_dimensions_default_off():
    cfg = DebuggerConfig()
    assert cfg.a11y is False
    assert cfg.visual_regression is False


def test_debugger_config_dimensions_enabled():
    cfg = DebuggerConfig(a11y=True, visual_regression=True)
    assert cfg.a11y is True
    assert cfg.visual_regression is True


# --- DebuggerResult audit_results ---


def test_debugger_result_audit_results_default_none():
    r = DebuggerResult(ok=True, status="green", iterations=1)
    assert r.audit_results is None


def test_debugger_result_with_audit_results():
    audit = AuditSummary(
        a11y=A11yResult(violations=[A11yViolation(rule_id="x", impact="minor", description="d")]),
    )
    r = DebuggerResult(ok=True, status="green", iterations=1, audit_results=audit)
    assert r.audit_results is not None
    assert r.audit_results.a11y is not None
    assert len(r.audit_results.a11y.violations) == 1


def test_debugger_result_audit_results_with_visual():
    audit = AuditSummary(visual=VisualResult())
    r = DebuggerResult(ok=True, status="green", iterations=1, audit_results=audit)
    assert r.audit_results is not None
    assert r.audit_results.visual is not None


def _make_passed_run(stdout: str = "", stderr: str = "") -> RunResult:
    return RunResult(exit_code=0, stdout=stdout, stderr=stderr, duration_ms=1000, status="passed")


def _make_failed_run() -> RunResult:
    return RunResult(
        exit_code=1,
        stdout="",
        stderr="Error: locator not found",
        duration_ms=1000,
        status="failed",
    )


def _bus() -> EventBus:
    return EventBus(job_id="test-job")


# --- Post-green audit: a11y ---


async def test_audit_a11y_emits_event_when_enabled():
    bus = _bus()
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    session = DebuggerSession(
        config=DebuggerConfig(a11y=True, flake_runs=1),
        bus=bus,
        runner=runner,
    )
    result = await session.debug_flow("test.spec.ts", "content", "flow-1")
    assert result.ok is True
    assert result.status == "green"
    assert result.audit_results is not None
    assert result.audit_results.a11y is not None
    a11y_events = [e for e in events if isinstance(e, A11yReport)]
    assert len(a11y_events) == 1


async def test_audit_visual_emits_event_when_enabled():
    bus = _bus()
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    session = DebuggerSession(
        config=DebuggerConfig(visual_regression=True, flake_runs=1),
        bus=bus,
        runner=runner,
    )
    result = await session.debug_flow("test.spec.ts", "content", "flow-1")
    assert result.ok is True
    assert result.audit_results is not None
    assert result.audit_results.visual is not None
    vis_events = [e for e in events if isinstance(e, VisualRegression)]
    assert len(vis_events) == 1


async def test_no_audit_when_dimensions_disabled():
    bus = _bus()
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    session = DebuggerSession(
        config=DebuggerConfig(flake_runs=1),
        bus=bus,
        runner=runner,
    )
    result = await session.debug_flow("test.spec.ts", "content", "flow-1")
    assert result.ok is True
    assert result.audit_results is None
    a11y_events = [e for e in events if isinstance(e, A11yReport)]
    vis_events = [e for e in events if isinstance(e, VisualRegression)]
    assert len(a11y_events) == 0
    assert len(vis_events) == 0


async def test_no_audit_when_test_not_green():
    bus = _bus()
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_failed_run()

    session = DebuggerSession(
        config=DebuggerConfig(a11y=True, visual_regression=True, max_iterations=1, flake_runs=1),
        bus=bus,
        runner=runner,
    )
    result = await session.debug_flow("test.spec.ts", "content", "flow-1")
    assert result.ok is False
    assert result.audit_results is None


async def test_audit_both_dimensions():
    bus = _bus()
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    session = DebuggerSession(
        config=DebuggerConfig(a11y=True, visual_regression=True, flake_runs=1),
        bus=bus,
        runner=runner,
    )
    result = await session.debug_flow("test.spec.ts", "content", "flow-1")
    assert result.ok is True
    assert result.audit_results is not None
    assert result.audit_results.a11y is not None
    assert result.audit_results.visual is not None


async def test_audit_uses_last_iteration_only():
    """Audit should parse only the final successful run, not earlier failed iterations."""
    bus = _bus()
    call_count = 0

    axe_stale = '{"violations":[{"id":"stale","impact":"critical","description":"d","nodes":[]}],"passes":[],"incomplete":[],"inapplicable":[]}'
    axe_fresh = '{"violations":[],"passes":[{"id":"a"}],"incomplete":[],"inapplicable":[]}'

    async def runner(path: str, content: str) -> RunResult:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return RunResult(
                exit_code=1,
                stdout=axe_stale,
                stderr="Error: locator not found",
                duration_ms=100,
                status="failed",
            )
        return RunResult(
            exit_code=0,
            stdout=axe_fresh,
            stderr="",
            duration_ms=100,
            status="passed",
        )

    session = DebuggerSession(
        config=DebuggerConfig(a11y=True, max_iterations=3, flake_runs=1),
        bus=bus,
        runner=runner,
    )
    result = await session.debug_flow("test.spec.ts", "content", "flow-1")
    assert result.ok is True
    assert result.audit_results is not None
    assert result.audit_results.a11y is not None
    assert result.audit_results.a11y.violations == []
    assert result.audit_results.a11y.passes == 1
