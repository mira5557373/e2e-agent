"""Tests for debugger dimension config and result fields."""

from e2e_agent.audit.types import A11yResult, A11yViolation, AuditSummary, VisualResult
from e2e_agent.debugger.types import DebuggerConfig, DebuggerResult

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
