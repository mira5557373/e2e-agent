"""Tests for runner type construction and defaults."""

from e2e_agent.runner.types import ParsedResult, PlaywrightOutput, TestSuite


def test_playwright_output_defaults():
    out = PlaywrightOutput(exit_code=0, stdout="ok", stderr="", duration_ms=500)
    assert out.exit_code == 0
    assert out.stdout == "ok"
    assert out.stderr == ""
    assert out.duration_ms == 500
    assert out.timed_out is False


def test_playwright_output_timed_out():
    out = PlaywrightOutput(
        exit_code=124, stdout="", stderr="timed out", duration_ms=30000, timed_out=True
    )
    assert out.timed_out is True
    assert out.exit_code == 124


def test_parsed_result_passed():
    r = ParsedResult(title="should login", status="passed", duration_ms=1500)
    assert r.title == "should login"
    assert r.status == "passed"
    assert r.error_message is None
    assert r.error_stack is None
    assert r.location is None
    assert r.attachments == []


def test_parsed_result_failed():
    r = ParsedResult(
        title="should fail",
        status="failed",
        duration_ms=2000,
        error_message="Expected /dashboard, got /login",
        error_stack="at test.spec.ts:5",
        location="test.spec.ts:3",
        attachments=["screenshot.png"],
    )
    assert r.status == "failed"
    assert r.error_message == "Expected /dashboard, got /login"
    assert r.attachments == ["screenshot.png"]


def test_parsed_result_timed_out_status():
    r = ParsedResult(title="slow test", status="timedOut", duration_ms=30000)
    assert r.status == "timedOut"


def test_parsed_result_skipped():
    r = ParsedResult(title="skipped test", status="skipped", duration_ms=0)
    assert r.status == "skipped"


def test_test_suite_defaults():
    suite = TestSuite(file="test.spec.ts", results=[])
    assert suite.file == "test.spec.ts"
    assert suite.results == []
    assert suite.total == 0
    assert suite.passed == 0
    assert suite.failed == 0
    assert suite.skipped == 0
    assert suite.duration_ms == 0


def test_test_suite_with_results():
    results = [
        ParsedResult(title="a", status="passed", duration_ms=100),
        ParsedResult(title="b", status="failed", duration_ms=200),
    ]
    suite = TestSuite(
        file="test.spec.ts", results=results, total=2, passed=1, failed=1, duration_ms=300
    )
    assert suite.total == 2
    assert suite.passed == 1
    assert suite.failed == 1
    assert len(suite.results) == 2
