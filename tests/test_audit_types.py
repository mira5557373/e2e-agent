"""Tests for audit result types."""

from e2e_agent.audit.types import (
    A11yResult,
    A11yViolation,
    AuditSummary,
    LighthouseResult,
    VisualDiff,
    VisualResult,
)

# --- A11yViolation ---


def test_a11y_violation_fields():
    v = A11yViolation(
        rule_id="color-contrast",
        impact="serious",
        description="Elements must have sufficient color contrast",
        help_url="https://dequeuniversity.com/rules/axe/4.4/color-contrast",
        target_selectors=["#header > h1"],
        html_snippet="<h1>Title</h1>",
    )
    assert v.rule_id == "color-contrast"
    assert v.impact == "serious"
    assert v.target_selectors == ["#header > h1"]


def test_a11y_violation_defaults():
    v = A11yViolation(
        rule_id="image-alt",
        impact="critical",
        description="Images must have alt text",
    )
    assert v.help_url == ""
    assert v.target_selectors == []
    assert v.html_snippet == ""


# --- A11yResult ---


def test_a11y_result_fields():
    r = A11yResult(
        violations=[
            A11yViolation(
                rule_id="color-contrast",
                impact="serious",
                description="contrast",
            )
        ],
        passes=10,
        incomplete=1,
        inapplicable=5,
        url="http://localhost:3000/",
    )
    assert len(r.violations) == 1
    assert r.passes == 10
    assert r.url == "http://localhost:3000/"
    assert r.timestamp == 0.0


def test_a11y_result_critical_count():
    r = A11yResult(
        violations=[
            A11yViolation(rule_id="a", impact="critical", description="d1"),
            A11yViolation(rule_id="b", impact="serious", description="d2"),
            A11yViolation(rule_id="c", impact="critical", description="d3"),
        ],
    )
    assert r.critical_count == 2


def test_a11y_result_empty():
    r = A11yResult()
    assert r.violations == []
    assert r.passes == 0
    assert r.critical_count == 0


# --- VisualDiff ---


def test_visual_diff_fields():
    d = VisualDiff(
        snapshot_name="homepage-desktop",
        actual_path="/tmp/actual.png",
        diff_percentage=2.5,
    )
    assert d.snapshot_name == "homepage-desktop"
    assert d.expected_path is None
    assert d.diff_path is None
    assert d.is_new_baseline is False


def test_visual_diff_new_baseline():
    d = VisualDiff(
        snapshot_name="login-mobile",
        actual_path="/tmp/actual.png",
        diff_percentage=0.0,
        is_new_baseline=True,
    )
    assert d.is_new_baseline is True


# --- VisualResult ---


def test_visual_result_fields():
    r = VisualResult(
        diffs=[
            VisualDiff(
                snapshot_name="home",
                actual_path="/tmp/a.png",
                diff_percentage=1.0,
            ),
            VisualDiff(
                snapshot_name="new",
                actual_path="/tmp/b.png",
                diff_percentage=0.0,
                is_new_baseline=True,
            ),
        ],
    )
    assert r.baselines_created == 1
    assert r.regressions_found == 1


def test_visual_result_empty():
    r = VisualResult()
    assert r.diffs == []
    assert r.baselines_created == 0
    assert r.regressions_found == 0


# --- LighthouseResult ---


def test_lighthouse_result_fields():
    r = LighthouseResult(
        performance_score=95.0,
        accessibility_score=88.0,
        best_practices_score=100.0,
        seo_score=92.0,
        url="http://localhost:3000/",
    )
    assert r.performance_score == 95.0
    assert r.url == "http://localhost:3000/"


def test_lighthouse_result_defaults():
    r = LighthouseResult()
    assert r.performance_score is None
    assert r.url == ""


# --- AuditSummary ---


def test_audit_summary_defaults():
    s = AuditSummary()
    assert s.a11y is None
    assert s.visual is None
    assert s.lighthouse is None


def test_audit_summary_has_results():
    s = AuditSummary(a11y=A11yResult(), visual=VisualResult())
    assert s.a11y is not None
    assert s.visual is not None
    assert s.lighthouse is None


def test_audit_summary_has_findings_empty():
    s = AuditSummary()
    assert s.has_findings is False


def test_audit_summary_has_findings_with_a11y():
    s = AuditSummary(
        a11y=A11yResult(violations=[A11yViolation(rule_id="x", impact="minor", description="d")]),
    )
    assert s.has_findings is True


def test_audit_summary_has_findings_with_visual():
    s = AuditSummary(
        visual=VisualResult(
            diffs=[VisualDiff(snapshot_name="s", actual_path="/tmp/a.png", diff_percentage=1.0)],
        ),
    )
    assert s.has_findings is True


# --- Package exports ---


def test_audit_package_exports():
    from e2e_agent.audit import (
        A11yResult,
        A11yViolation,
        AuditSummary,
        LighthouseResult,
        VisualDiff,
        VisualResult,
        parse_axe_results,
        parse_lighthouse,
        parse_visual_output,
    )

    assert A11yViolation is not None
    assert A11yResult is not None
    assert VisualDiff is not None
    assert VisualResult is not None
    assert LighthouseResult is not None
    assert AuditSummary is not None
    assert parse_axe_results is not None
    assert parse_visual_output is not None
    assert parse_lighthouse is not None
