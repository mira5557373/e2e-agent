"""Parse Playwright JSON reporter output and convert to RunResult."""

from __future__ import annotations

import json

from e2e_agent.debugger.types import RunResult
from e2e_agent.runner.types import ParsedResult, PlaywrightOutput, TestSuite


def parse_json_report(json_str: str) -> TestSuite | None:
    """Parse Playwright JSON reporter output into a TestSuite.

    Returns None if the input is not valid JSON or lacks expected structure.
    """
    try:
        data = json.loads(json_str)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None

    if not isinstance(data, dict):
        return None

    suites = data.get("suites", [])
    if not isinstance(suites, list):
        return None

    results: list[ParsedResult] = []
    _walk_suites(suites, results)

    passed = sum(1 for r in results if r.status == "passed")
    failed = sum(1 for r in results if r.status in ("failed", "timedOut"))
    skipped = sum(1 for r in results if r.status == "skipped")
    total_duration = sum(r.duration_ms for r in results)

    file = suites[0].get("file", "") if suites else ""

    return TestSuite(
        file=file,
        results=results,
        total=len(results),
        passed=passed,
        failed=failed,
        skipped=skipped,
        duration_ms=total_duration,
    )


def _walk_suites(suites: list, results: list[ParsedResult]) -> None:
    for suite in suites:
        for spec in suite.get("specs", []):
            for test in spec.get("tests", []):
                for result in test.get("results", []):
                    errors = result.get("errors", [])
                    error_msg = errors[0].get("message", "") if errors else None
                    error_stack = errors[0].get("stack", "") if errors else None
                    attachments = [
                        a["path"]
                        for a in result.get("attachments", [])
                        if isinstance(a, dict) and a.get("path")
                    ]

                    results.append(
                        ParsedResult(
                            title=spec.get("title", ""),
                            status=result.get("status", "failed"),
                            duration_ms=result.get("duration", 0),
                            error_message=error_msg if error_msg else None,
                            error_stack=error_stack if error_stack else None,
                            location=f"{suite.get('file', '')}:{spec.get('line', 0)}",
                            attachments=attachments,
                        )
                    )
        _walk_suites(suite.get("suites", []), results)


def output_to_run_result(output: PlaywrightOutput, suite: TestSuite | None = None) -> RunResult:
    """Convert PlaywrightOutput + optional parsed suite into a debugger RunResult."""
    if output.timed_out:
        status = "error"
    elif output.exit_code == 0:
        status = "passed"
    else:
        status = "failed"

    screenshot_paths: list[str] = []
    trace_path: str | None = None

    if suite:
        for r in suite.results:
            for att in r.attachments:
                if att.endswith((".png", ".jpg", ".jpeg")):
                    screenshot_paths.append(att)
                elif att.endswith(".zip") and trace_path is None:
                    trace_path = att

    return RunResult(
        exit_code=output.exit_code,
        stdout=output.stdout,
        stderr=output.stderr,
        duration_ms=output.duration_ms,
        status=status,
        trace_path=trace_path,
        screenshot_paths=screenshot_paths,
    )
