"""Tests for Playwright JSON report parsing and RunResult conversion."""

import json

from e2e_agent.debugger.types import RunResult
from e2e_agent.runner.parser import (
    output_to_run_result,
    parse_json_report,
)
from e2e_agent.runner.types import (
    ParsedResult,
    PlaywrightOutput,
    TestSuite,
)

PASSING_REPORT = json.dumps(
    {
        "config": {},
        "suites": [
            {
                "title": "example.spec.ts",
                "file": "tests/example.spec.ts",
                "specs": [
                    {
                        "title": "should display homepage",
                        "ok": True,
                        "line": 3,
                        "tests": [
                            {
                                "projectName": "chromium",
                                "results": [
                                    {
                                        "status": "passed",
                                        "duration": 1500,
                                        "errors": [],
                                        "attachments": [],
                                    }
                                ],
                            }
                        ],
                    }
                ],
                "suites": [],
            }
        ],
    }
)

FAILING_REPORT = json.dumps(
    {
        "config": {},
        "suites": [
            {
                "title": "failing.spec.ts",
                "file": "tests/failing.spec.ts",
                "specs": [
                    {
                        "title": "should navigate to dashboard",
                        "ok": False,
                        "line": 3,
                        "tests": [
                            {
                                "projectName": "chromium",
                                "results": [
                                    {
                                        "status": "failed",
                                        "duration": 2000,
                                        "errors": [
                                            {
                                                "message": "expect(received).toHaveURL(expected)\n"
                                                'Expected: "/dashboard"\n'
                                                'Received: "/login"',
                                                "stack": "Error: expect...\n    at tests/failing.spec.ts:5:3",
                                            }
                                        ],
                                        "attachments": [
                                            {
                                                "name": "screenshot",
                                                "contentType": "image/png",
                                                "path": "test-results/test-failed-1.png",
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ],
                "suites": [],
            }
        ],
    }
)

MULTI_TEST_REPORT = json.dumps(
    {
        "config": {},
        "suites": [
            {
                "title": "multi.spec.ts",
                "file": "tests/multi.spec.ts",
                "specs": [
                    {
                        "title": "test a",
                        "ok": True,
                        "line": 3,
                        "tests": [
                            {
                                "projectName": "chromium",
                                "results": [
                                    {
                                        "status": "passed",
                                        "duration": 100,
                                        "errors": [],
                                        "attachments": [],
                                    }
                                ],
                            }
                        ],
                    },
                    {
                        "title": "test b",
                        "ok": False,
                        "line": 8,
                        "tests": [
                            {
                                "projectName": "chromium",
                                "results": [
                                    {
                                        "status": "failed",
                                        "duration": 200,
                                        "errors": [{"message": "assertion failed", "stack": ""}],
                                        "attachments": [],
                                    }
                                ],
                            }
                        ],
                    },
                    {
                        "title": "test c",
                        "ok": True,
                        "line": 13,
                        "tests": [
                            {
                                "projectName": "chromium",
                                "results": [
                                    {
                                        "status": "skipped",
                                        "duration": 0,
                                        "errors": [],
                                        "attachments": [],
                                    }
                                ],
                            }
                        ],
                    },
                ],
                "suites": [],
            }
        ],
    }
)

NESTED_SUITE_REPORT = json.dumps(
    {
        "config": {},
        "suites": [
            {
                "title": "nested.spec.ts",
                "file": "tests/nested.spec.ts",
                "specs": [],
                "suites": [
                    {
                        "title": "describe block",
                        "file": "tests/nested.spec.ts",
                        "specs": [
                            {
                                "title": "inner test",
                                "ok": True,
                                "line": 5,
                                "tests": [
                                    {
                                        "projectName": "chromium",
                                        "results": [
                                            {
                                                "status": "passed",
                                                "duration": 300,
                                                "errors": [],
                                                "attachments": [],
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                        "suites": [],
                    }
                ],
            }
        ],
    }
)


def test_parse_passing_report():
    suite = parse_json_report(PASSING_REPORT)
    assert suite is not None
    assert suite.file == "tests/example.spec.ts"
    assert suite.total == 1
    assert suite.passed == 1
    assert suite.failed == 0
    assert suite.results[0].title == "should display homepage"
    assert suite.results[0].status == "passed"
    assert suite.results[0].duration_ms == 1500


def test_parse_failing_report():
    suite = parse_json_report(FAILING_REPORT)
    assert suite is not None
    assert suite.total == 1
    assert suite.passed == 0
    assert suite.failed == 1
    r = suite.results[0]
    assert r.title == "should navigate to dashboard"
    assert r.status == "failed"
    assert "toHaveURL" in (r.error_message or "")
    assert r.attachments == ["test-results/test-failed-1.png"]


def test_parse_multi_test_report():
    suite = parse_json_report(MULTI_TEST_REPORT)
    assert suite is not None
    assert suite.total == 3
    assert suite.passed == 1
    assert suite.failed == 1
    assert suite.skipped == 1


def test_parse_nested_suite():
    suite = parse_json_report(NESTED_SUITE_REPORT)
    assert suite is not None
    assert suite.total == 1
    assert suite.results[0].title == "inner test"


def test_parse_invalid_json():
    assert parse_json_report("not json at all") is None


def test_parse_empty_string():
    assert parse_json_report("") is None


def test_parse_empty_suites():
    suite = parse_json_report(json.dumps({"config": {}, "suites": []}))
    assert suite is not None
    assert suite.total == 0
    assert suite.results == []


def test_parse_suites_not_a_list():
    assert parse_json_report(json.dumps({"config": {}, "suites": "not a list"})) is None


def test_parse_suites_null():
    assert parse_json_report(json.dumps({"config": {}, "suites": None})) is None


def test_output_to_run_result_passed():
    output = PlaywrightOutput(exit_code=0, stdout="", stderr="", duration_ms=1000)
    result = output_to_run_result(output)
    assert isinstance(result, RunResult)
    assert result.status == "passed"
    assert result.exit_code == 0
    assert result.duration_ms == 1000


def test_output_to_run_result_failed():
    output = PlaywrightOutput(exit_code=1, stdout="", stderr="1 failed", duration_ms=2000)
    result = output_to_run_result(output)
    assert result.status == "failed"
    assert result.exit_code == 1


def test_output_to_run_result_timed_out():
    output = PlaywrightOutput(
        exit_code=124, stdout="", stderr="timeout", duration_ms=30000, timed_out=True
    )
    result = output_to_run_result(output)
    assert result.status == "error"


def test_output_to_run_result_with_suite_artifacts():
    output = PlaywrightOutput(exit_code=1, stdout="", stderr="", duration_ms=2000)
    suite = TestSuite(
        file="test.spec.ts",
        results=[
            ParsedResult(
                title="t",
                status="failed",
                duration_ms=1000,
                attachments=["results/screenshot.png", "results/trace.zip"],
            ),
        ],
        total=1,
        failed=1,
    )
    result = output_to_run_result(output, suite)
    assert result.screenshot_paths == ["results/screenshot.png"]
    assert result.trace_path == "results/trace.zip"


def test_output_to_run_result_no_suite():
    output = PlaywrightOutput(exit_code=1, stdout="", stderr="crash", duration_ms=500)
    result = output_to_run_result(output, None)
    assert result.status == "failed"
    assert result.screenshot_paths == []
    assert result.trace_path is None
