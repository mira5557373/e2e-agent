# P1.M9 Playwright Runner + Existing Tests Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the `playwright_runner.*` and `existing_tests.*` tool groups with real implementations replacing stubs -- subprocess Playwright execution, JSON report parsing, test file scanning/reading, coverage loading, and convention extraction (spec sections 6.3, 5.3, 12 Phase 1).

**Architecture:** Two new packages: `e2e_agent/runner/` wraps async subprocess execution of `npx playwright test` with JSON reporter parsing and conversion to `RunResult` (the Debugger's input type). `e2e_agent/existing_tests/` provides filesystem scanning, content reading, KnowledgeStore coverage lookup, and regex-based convention extraction from existing Playwright/TypeScript test files. Both packages expose `register_*_tools(registry)` functions that register real `ToolDef` handlers. The existing `register_p1_tools` gains a `skip_groups` parameter so callers can substitute real implementations for specific tool groups without conflicts.

**Tech Stack:** Python 3.11+, asyncio (subprocess), json (stdlib), re (stdlib), pathlib (stdlib), existing e2e_agent types/enums/tools/policies/knowledge.

---

## File Structure

```
e2e_agent/
  runner/
    __init__.py            -- CREATE: package exports
    types.py               -- CREATE: PlaywrightOutput, ParsedResult, TestSuite
    parser.py              -- CREATE: parse_json_report, output_to_run_result
    executor.py            -- CREATE: run_spec (async subprocess)
    handlers.py            -- CREATE: runner_run, runner_parse_result, runner_update_snapshots,
                                      register_runner_tools
  existing_tests/
    __init__.py            -- CREATE: package exports
    types.py               -- CREATE: TestFileInfo, ConventionReport, CoverageEntry
    scanner.py             -- CREATE: list_test_files
    reader.py              -- CREATE: read_test_file
    coverage.py            -- CREATE: load_coverage
    conventions.py         -- CREATE: extract_conventions
    handlers.py            -- CREATE: et_list, et_read, et_coverage, et_conventions,
                                      register_existing_tests_tools
  tools/
    stubs.py               -- MODIFY: add skip_groups param to register_p1_tools

tests/
  conftest.py              -- MODIFY: add sample_test_dir fixture
  test_runner_types.py     -- CREATE
  test_runner_parser.py    -- CREATE
  test_runner_executor.py  -- CREATE
  test_runner_handlers.py  -- CREATE
  test_et_types.py         -- CREATE
  test_et_scanner.py       -- CREATE
  test_et_reader.py        -- CREATE
  test_et_coverage.py      -- CREATE
  test_et_conventions.py   -- CREATE
  test_et_handlers.py      -- CREATE
  test_runner_integration.py        -- CREATE
  test_et_integration.py            -- CREATE
```

---

### Task 1: Runner types + package scaffold

**Files:**
- Create: `e2e_agent/runner/__init__.py`
- Create: `e2e_agent/runner/types.py`
- Create: `tests/test_runner_types.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_runner_types.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_runner_types.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.runner'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/runner/__init__.py`:

```python
"""Playwright runner: subprocess execution, JSON parsing, tool handlers."""
```

Create `e2e_agent/runner/types.py`:

```python
"""Runner-specific types: subprocess output, parsed results, test suite."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class PlaywrightOutput:
    """Raw output from a Playwright subprocess execution."""

    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False


@dataclass
class ParsedResult:
    """A single test result parsed from Playwright JSON reporter output."""

    title: str
    status: Literal["passed", "failed", "timedOut", "skipped", "interrupted"]
    duration_ms: int
    error_message: str | None = None
    error_stack: str | None = None
    location: str | None = None
    attachments: list[str] = field(default_factory=list)


@dataclass
class TestSuite:
    """Aggregated test suite results from a Playwright run."""

    file: str
    results: list[ParsedResult]
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    duration_ms: int = 0
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_runner_types.py -v`
Expected: All 8 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/runner/__init__.py e2e_agent/runner/types.py tests/test_runner_types.py
git commit -m "feat: add Runner types and package scaffold"
```

---

### Task 2: JSON report parser + RunResult converter

**Files:**
- Create: `e2e_agent/runner/parser.py`
- Create: `tests/test_runner_parser.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_runner_parser.py`:

```python
"""Tests for Playwright JSON report parsing and RunResult conversion."""

import json

from e2e_agent.debugger.types import RunResult
from e2e_agent.runner.parser import output_to_run_result, parse_json_report
from e2e_agent.runner.types import PlaywrightOutput, TestSuite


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
                                "results": [{"status": "passed", "duration": 100, "errors": [], "attachments": []}],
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
                                "results": [{"status": "skipped", "duration": 0, "errors": [], "attachments": []}],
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
                                            {"status": "passed", "duration": 300, "errors": [], "attachments": []}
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_runner_parser.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.runner.parser'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/runner/parser.py`:

```python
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


def output_to_run_result(
    output: PlaywrightOutput, suite: TestSuite | None = None
) -> RunResult:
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_runner_parser.py -v`
Expected: All 13 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/runner/parser.py tests/test_runner_parser.py
git commit -m "feat: add Playwright JSON report parser and RunResult converter"
```

---

### Task 3: Async subprocess executor

**Files:**
- Create: `e2e_agent/runner/executor.py`
- Create: `tests/test_runner_executor.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_runner_executor.py`:

```python
"""Tests for Playwright subprocess executor (mocked subprocess)."""

from unittest.mock import AsyncMock, MagicMock, patch

from e2e_agent.runner.executor import run_spec
from e2e_agent.runner.types import PlaywrightOutput


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_passed(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b'{"suites": []}', b"")
    mock_proc.returncode = 0
    mock_exec.return_value = mock_proc

    result = await run_spec("test.spec.ts", project_root="/tmp/project")
    assert isinstance(result, PlaywrightOutput)
    assert result.exit_code == 0
    assert result.timed_out is False
    assert result.stdout == '{"suites": []}'
    assert result.stderr == ""
    assert result.duration_ms > 0


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_failed(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b'{"suites": []}', b"1 test failed")
    mock_proc.returncode = 1
    mock_exec.return_value = mock_proc

    result = await run_spec("test.spec.ts", project_root="/tmp/project")
    assert result.exit_code == 1
    assert result.timed_out is False
    assert result.stderr == "1 test failed"


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_timeout(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.side_effect = TimeoutError()
    mock_proc.kill = MagicMock()
    mock_proc.wait = AsyncMock()
    mock_exec.return_value = mock_proc

    result = await run_spec("test.spec.ts", project_root="/tmp/project", timeout_s=1)
    assert result.timed_out is True
    assert result.exit_code == 124
    mock_proc.kill.assert_called_once()


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_command_construction(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b"{}", b"")
    mock_proc.returncode = 0
    mock_exec.return_value = mock_proc

    await run_spec(
        "tests/login.spec.ts",
        project_root="/app",
        headed=True,
        workers=2,
    )

    call_args = mock_exec.call_args
    cmd = call_args[0]
    assert "npx" in cmd[0]
    assert "playwright" in cmd
    assert "test" in cmd
    assert "tests/login.spec.ts" in cmd
    assert "--reporter=json" in cmd
    assert "--workers=2" in cmd
    assert "--headed" in cmd


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_default_workers(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b"{}", b"")
    mock_proc.returncode = 0
    mock_exec.return_value = mock_proc

    await run_spec("test.spec.ts", project_root="/app")

    call_args = mock_exec.call_args
    cmd = call_args[0]
    assert "--workers=1" in cmd
    assert "--headed" not in cmd


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_cwd(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b"{}", b"")
    mock_proc.returncode = 0
    mock_exec.return_value = mock_proc

    await run_spec("test.spec.ts", project_root="/my/project")

    call_kwargs = mock_exec.call_args[1]
    assert call_kwargs["cwd"] == "/my/project"


@patch("e2e_agent.runner.executor.asyncio.create_subprocess_exec")
async def test_run_spec_captures_stderr(mock_exec):
    mock_proc = AsyncMock()
    mock_proc.communicate.return_value = (b"", b"Error: Cannot find module")
    mock_proc.returncode = 1
    mock_exec.return_value = mock_proc

    result = await run_spec("test.spec.ts", project_root="/tmp")
    assert "Cannot find module" in result.stderr
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_runner_executor.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.runner.executor'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/runner/executor.py`:

```python
"""Async subprocess execution of Playwright test runner."""

from __future__ import annotations

import asyncio
import time

from e2e_agent.runner.types import PlaywrightOutput


async def run_spec(
    spec_path: str,
    *,
    project_root: str,
    timeout_s: int = 300,
    headed: bool = False,
    workers: int = 1,
) -> PlaywrightOutput:
    """Run a Playwright test spec via npx subprocess.

    Returns PlaywrightOutput with captured stdout/stderr and timing.
    Enforces timeout_s; sets timed_out=True and exit_code=124 on timeout.
    """
    cmd = [
        "npx",
        "playwright",
        "test",
        spec_path,
        "--reporter=json",
        f"--workers={workers}",
    ]
    if headed:
        cmd.append("--headed")

    start = time.monotonic()
    timed_out = False
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=project_root,
        )
        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            proc.communicate(), timeout=timeout_s
        )
        exit_code = proc.returncode or 0
    except TimeoutError:
        proc.kill()
        await proc.wait()
        stdout_bytes = b""
        stderr_bytes = b"Test execution timed out"
        exit_code = 124
        timed_out = True

    elapsed_ms = int((time.monotonic() - start) * 1000)
    return PlaywrightOutput(
        exit_code=exit_code,
        stdout=stdout_bytes.decode("utf-8", errors="replace"),
        stderr=stderr_bytes.decode("utf-8", errors="replace"),
        duration_ms=elapsed_ms,
        timed_out=timed_out,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_runner_executor.py -v`
Expected: All 7 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/runner/executor.py tests/test_runner_executor.py
git commit -m "feat: add async Playwright subprocess executor"
```

---

### Task 4: Runner tool handlers + registration

**Files:**
- Create: `e2e_agent/runner/handlers.py`
- Create: `tests/test_runner_handlers.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_runner_handlers.py`:

```python
"""Tests for runner tool handler functions and registration."""

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from e2e_agent.enums import ToolGroup
from e2e_agent.runner.handlers import (
    register_runner_tools,
    runner_parse_result,
    runner_run,
    runner_update_snapshots,
)
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry


def _make_ctx(tmp_path: Path) -> ToolContext:
    from e2e_agent.events import EventBus
    from e2e_agent.policies import NetworkPolicy, PathPolicy

    return ToolContext(
        project_root=tmp_path,
        path_policy=PathPolicy(
            project_root=tmp_path,
            test_dirs=[tmp_path / "tests"],
            patchable_paths=[],
            readable_paths=[tmp_path],
        ),
        network_policy=NetworkPolicy(
            base_url="http://localhost:3000",
            allow_domains=[],
            deny_domains=[],
        ),
        bus=EventBus(job_id="test-job"),
    )


@patch("e2e_agent.runner.handlers.run_spec")
@patch("e2e_agent.runner.handlers.parse_json_report")
async def test_runner_run_passed(mock_parse, mock_run, tmp_path):
    from e2e_agent.runner.types import PlaywrightOutput, TestSuite

    mock_run.return_value = PlaywrightOutput(
        exit_code=0, stdout='{"suites": []}', stderr="", duration_ms=1000
    )
    mock_parse.return_value = TestSuite(
        file="test.spec.ts", results=[], total=0, passed=0
    )

    ctx = _make_ctx(tmp_path)
    result = await runner_run(ctx, spec_path="tests/login.spec.ts")
    assert result.ok is True
    assert result.value is not None
    assert result.value.status == "passed"


@patch("e2e_agent.runner.handlers.run_spec")
@patch("e2e_agent.runner.handlers.parse_json_report")
async def test_runner_run_failed(mock_parse, mock_run, tmp_path):
    from e2e_agent.runner.types import PlaywrightOutput

    mock_run.return_value = PlaywrightOutput(
        exit_code=1, stdout="{}", stderr="1 failed", duration_ms=2000
    )
    mock_parse.return_value = None

    ctx = _make_ctx(tmp_path)
    result = await runner_run(ctx, spec_path="tests/login.spec.ts")
    assert result.ok is True
    assert result.value is not None
    assert result.value.status == "failed"


@patch("e2e_agent.runner.handlers.run_spec")
async def test_runner_run_timeout(mock_run, tmp_path):
    from e2e_agent.runner.types import PlaywrightOutput

    mock_run.return_value = PlaywrightOutput(
        exit_code=124, stdout="", stderr="timed out", duration_ms=30000, timed_out=True
    )

    ctx = _make_ctx(tmp_path)
    result = await runner_run(ctx, spec_path="test.spec.ts")
    assert result.ok is True
    assert result.value.status == "error"


async def test_runner_parse_result(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await runner_parse_result(
        ctx,
        stdout='{"config":{},"suites":[{"title":"t.spec.ts","file":"t.spec.ts",'
        '"specs":[{"title":"test a","ok":true,"line":1,"tests":[{"projectName":"c",'
        '"results":[{"status":"passed","duration":100,"errors":[],"attachments":[]}]}]}],'
        '"suites":[]}]}',
        stderr="",
        exit_code=0,
    )
    assert result.ok is True
    assert result.value is not None
    assert result.value.total == 1
    assert result.value.passed == 1


async def test_runner_parse_result_invalid_json(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await runner_parse_result(ctx, stdout="not json", stderr="", exit_code=1)
    assert result.ok is False


async def test_runner_update_snapshots_p1(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await runner_update_snapshots(ctx)
    assert result.ok is False
    assert "not available" in (result.error or "").lower()


def test_register_runner_tools():
    registry = ToolRegistry()
    register_runner_tools(registry)

    tools = registry.list_group(ToolGroup.PLAYWRIGHT_RUNNER)
    names = sorted(t.name for t in tools)
    assert names == ["parse_result", "run", "update_snapshots"]


def test_runner_run_timeout_config():
    from e2e_agent.runner.handlers import runner_run

    td = runner_run._tool_def
    assert td.timeout_s == 60.0
    assert td.group == ToolGroup.PLAYWRIGHT_RUNNER


def test_runner_parse_result_read_only():
    from e2e_agent.runner.handlers import runner_parse_result

    td = runner_parse_result._tool_def
    assert td.read_only is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_runner_handlers.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.runner.handlers'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/runner/handlers.py`:

```python
"""Tool handlers for the playwright_runner.* tool group (spec section 6.3)."""

from __future__ import annotations

from typing import Any

from e2e_agent.enums import ErrorKind, ToolGroup
from e2e_agent.runner.executor import run_spec
from e2e_agent.runner.parser import output_to_run_result, parse_json_report
from e2e_agent.tools.registry import ToolDef, ToolRegistry, tool_def
from e2e_agent.types import ToolResult


@tool_def(
    "run",
    ToolGroup.PLAYWRIGHT_RUNNER,
    timeout_s=60.0,
    description="Run a Playwright test spec and return RunResult",
)
async def runner_run(ctx: Any, *, spec_path: str) -> ToolResult:
    """Execute a Playwright spec via subprocess and return the RunResult."""
    project_root = str(ctx.project_root)
    timeout_s = 300
    headed = False
    workers = 1

    config = ctx.config
    if config is not None:
        if hasattr(config, "budgets"):
            timeout_s = getattr(config.budgets, "per_spec_exec_timeout_s", 300)
        if hasattr(config, "runner"):
            headed = getattr(config.runner, "headed", False)
            workers = getattr(config.runner, "workers", 1)

    output = await run_spec(
        spec_path,
        project_root=project_root,
        timeout_s=timeout_s,
        headed=headed,
        workers=workers,
    )

    suite = parse_json_report(output.stdout)
    run_result = output_to_run_result(output, suite)
    return ToolResult(ok=True, value=run_result)


@tool_def(
    "parse_result",
    ToolGroup.PLAYWRIGHT_RUNNER,
    timeout_s=5.0,
    description="Parse Playwright JSON reporter output into a TestSuite",
    read_only=True,
)
async def runner_parse_result(
    ctx: Any, *, stdout: str, stderr: str = "", exit_code: int = 1
) -> ToolResult:
    """Parse raw Playwright output into structured TestSuite."""
    suite = parse_json_report(stdout)
    if suite is None:
        return ToolResult(
            ok=False,
            error="Could not parse Playwright JSON output",
            error_kind=ErrorKind.INVALID,
        )
    return ToolResult(ok=True, value=suite)


@tool_def(
    "update_snapshots",
    ToolGroup.PLAYWRIGHT_RUNNER,
    timeout_s=60.0,
    description="Update visual snapshots (not available in P1)",
)
async def runner_update_snapshots(ctx: Any) -> ToolResult:
    """Visual snapshot updates are not available in Phase 1."""
    return ToolResult(
        ok=False,
        error="Visual snapshot updates not available in P1",
        error_kind=ErrorKind.FORBIDDEN,
    )


def register_runner_tools(registry: ToolRegistry) -> None:
    """Register real playwright_runner.* tool implementations."""
    for fn in [runner_run, runner_parse_result, runner_update_snapshots]:
        registry.register(fn._tool_def)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_runner_handlers.py -v`
Expected: All 9 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/runner/handlers.py tests/test_runner_handlers.py
git commit -m "feat: add runner tool handlers and registration"
```

---

### Task 5: Existing tests types + package scaffold

**Files:**
- Create: `e2e_agent/existing_tests/__init__.py`
- Create: `e2e_agent/existing_tests/types.py`
- Create: `tests/test_et_types.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_et_types.py`:

```python
"""Tests for existing_tests type construction and defaults."""

from e2e_agent.existing_tests.types import ConventionReport, CoverageEntry, TestFileInfo


def test_test_file_info():
    info = TestFileInfo(
        path="/app/tests/login.spec.ts",
        relative_path="tests/login.spec.ts",
        size_bytes=1024,
        line_count=45,
    )
    assert info.path == "/app/tests/login.spec.ts"
    assert info.relative_path == "tests/login.spec.ts"
    assert info.size_bytes == 1024
    assert info.line_count == 45


def test_convention_report_defaults():
    report = ConventionReport(
        import_patterns=["@playwright/test"],
        fixture_names=["page"],
        naming_pattern="kebab-case",
        assertion_styles=["toHaveURL", "toBeVisible"],
        selector_patterns=["getByRole", "getByTestId"],
        sample_count=3,
    )
    assert report.sample_count == 3
    assert report.has_support_dir is False
    assert report.has_auth_setup is False
    assert report.has_custom_fixtures is False


def test_convention_report_with_extras():
    report = ConventionReport(
        import_patterns=[],
        fixture_names=[],
        naming_pattern="camelCase",
        assertion_styles=[],
        selector_patterns=[],
        sample_count=0,
        has_support_dir=True,
        has_auth_setup=True,
        has_custom_fixtures=True,
    )
    assert report.has_support_dir is True
    assert report.has_auth_setup is True
    assert report.has_custom_fixtures is True


def test_coverage_entry():
    entry = CoverageEntry(
        route="/login",
        test_files=["tests/login.spec.ts"],
        assertions=5,
    )
    assert entry.route == "/login"
    assert entry.test_files == ["tests/login.spec.ts"]
    assert entry.assertions == 5


def test_coverage_entry_multiple_files():
    entry = CoverageEntry(
        route="/dashboard",
        test_files=["tests/dash.spec.ts", "tests/dash-nav.spec.ts"],
        assertions=12,
    )
    assert len(entry.test_files) == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_et_types.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.existing_tests'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/existing_tests/__init__.py`:

```python
"""Existing tests: scan, read, coverage, and convention extraction."""
```

Create `e2e_agent/existing_tests/types.py`:

```python
"""Existing-tests-specific types: file info, conventions, coverage."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TestFileInfo:
    """Metadata about a discovered test file."""

    path: str
    relative_path: str
    size_bytes: int
    line_count: int


@dataclass
class ConventionReport:
    """Patterns extracted from existing test files."""

    import_patterns: list[str]
    fixture_names: list[str]
    naming_pattern: str
    assertion_styles: list[str]
    selector_patterns: list[str]
    sample_count: int
    has_support_dir: bool = False
    has_auth_setup: bool = False
    has_custom_fixtures: bool = False


@dataclass
class CoverageEntry:
    """Route-to-test-file mapping from the KnowledgeStore coverage_map."""

    route: str
    test_files: list[str] = field(default_factory=list)
    assertions: int = 0
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_et_types.py -v`
Expected: All 5 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/existing_tests/__init__.py e2e_agent/existing_tests/types.py tests/test_et_types.py
git commit -m "feat: add existing_tests types and package scaffold"
```

---

### Task 6: Test file scanner

**Files:**
- Create: `e2e_agent/existing_tests/scanner.py`
- Create: `tests/test_et_scanner.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_et_scanner.py`:

```python
"""Tests for test file scanning (existing_tests.list)."""

from pathlib import Path

from e2e_agent.existing_tests.scanner import list_test_files
from e2e_agent.existing_tests.types import TestFileInfo


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_list_spec_ts_files(tmp_path):
    _write(tmp_path / "login.spec.ts", 'test("login", () => {});')
    _write(tmp_path / "checkout.spec.ts", 'test("checkout", () => {});')

    result = list_test_files(tmp_path)
    assert len(result) == 2
    paths = sorted(r.relative_path for r in result)
    assert paths == ["checkout.spec.ts", "login.spec.ts"]


def test_list_test_ts_files(tmp_path):
    _write(tmp_path / "auth.test.ts", 'test("auth", () => {});')

    result = list_test_files(tmp_path)
    assert len(result) == 1
    assert result[0].relative_path == "auth.test.ts"


def test_list_nested_files(tmp_path):
    _write(tmp_path / "auth" / "login.spec.ts", 'test("login", () => {});')
    _write(tmp_path / "auth" / "signup.spec.ts", 'test("signup", () => {});')

    result = list_test_files(tmp_path)
    paths = sorted(r.relative_path for r in result)
    assert len(paths) == 2
    assert "auth/login.spec.ts" in paths
    assert "auth/signup.spec.ts" in paths


def test_list_ignores_non_test_files(tmp_path):
    _write(tmp_path / "utils.ts", "export const foo = 1;")
    _write(tmp_path / "fixtures.ts", "export const test = base.extend({});")
    _write(tmp_path / "login.spec.ts", 'test("login", () => {});')

    result = list_test_files(tmp_path)
    assert len(result) == 1
    assert result[0].relative_path == "login.spec.ts"


def test_list_empty_dir(tmp_path):
    result = list_test_files(tmp_path)
    assert result == []


def test_list_includes_js_files(tmp_path):
    _write(tmp_path / "legacy.spec.js", 'test("legacy", () => {});')
    _write(tmp_path / "modern.test.js", 'test("modern", () => {});')

    result = list_test_files(tmp_path)
    assert len(result) == 2


def test_list_custom_patterns(tmp_path):
    _write(tmp_path / "my.e2e.ts", 'test("e2e", () => {});')
    _write(tmp_path / "login.spec.ts", 'test("login", () => {});')

    result = list_test_files(tmp_path, patterns=["**/*.e2e.ts"])
    assert len(result) == 1
    assert result[0].relative_path == "my.e2e.ts"


def test_list_returns_metadata(tmp_path):
    content = 'import { test } from "@playwright/test";\ntest("a", () => {});\n'
    _write(tmp_path / "a.spec.ts", content)

    result = list_test_files(tmp_path)
    assert len(result) == 1
    info = result[0]
    assert isinstance(info, TestFileInfo)
    assert info.size_bytes == len(content.encode("utf-8"))
    assert info.line_count == 2
    assert str(tmp_path) in info.path
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_et_scanner.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.existing_tests.scanner'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/existing_tests/scanner.py`:

```python
"""Scan test directories for existing Playwright/TypeScript test files."""

from __future__ import annotations

from pathlib import Path

from e2e_agent.existing_tests.types import TestFileInfo

DEFAULT_PATTERNS: list[str] = [
    "**/*.spec.ts",
    "**/*.spec.js",
    "**/*.test.ts",
    "**/*.test.js",
]


def list_test_files(
    test_dir: Path,
    *,
    patterns: list[str] | None = None,
) -> list[TestFileInfo]:
    """List test files matching glob patterns under test_dir."""
    use_patterns = patterns if patterns is not None else DEFAULT_PATTERNS

    seen: set[Path] = set()
    results: list[TestFileInfo] = []

    for pattern in use_patterns:
        for p in test_dir.glob(pattern):
            if not p.is_file() or p in seen:
                continue
            seen.add(p)
            content = p.read_bytes()
            line_count = content.count(b"\n")
            if content and not content.endswith(b"\n"):
                line_count += 1

            rel = p.relative_to(test_dir)
            results.append(
                TestFileInfo(
                    path=str(p),
                    relative_path=str(rel).replace("\\", "/"),
                    size_bytes=len(content),
                    line_count=line_count,
                )
            )

    return sorted(results, key=lambda f: f.relative_path)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_et_scanner.py -v`
Expected: All 9 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/existing_tests/scanner.py tests/test_et_scanner.py
git commit -m "feat: add test file scanner for existing_tests.list"
```

---

### Task 7: Test file reader

**Files:**
- Create: `e2e_agent/existing_tests/reader.py`
- Create: `tests/test_et_reader.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_et_reader.py`:

```python
"""Tests for test file reader (existing_tests.read) with PathPolicy enforcement."""

from pathlib import Path

import pytest

from e2e_agent.exceptions import PathPolicyViolation
from e2e_agent.existing_tests.reader import read_test_file
from e2e_agent.policies import PathPolicy


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_read_test_file(tmp_path):
    content = 'import { test } from "@playwright/test";\ntest("a", () => {});\n'
    _write(tmp_path / "tests" / "a.spec.ts", content)

    policy = PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[],
        readable_paths=[tmp_path / "tests"],
    )
    result = read_test_file(tmp_path / "tests" / "a.spec.ts", path_policy=policy)
    assert result == content


def test_read_outside_readable_paths(tmp_path):
    _write(tmp_path / "secret" / "creds.ts", "secret")

    policy = PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[],
        readable_paths=[tmp_path / "tests"],
    )
    with pytest.raises(PathPolicyViolation):
        read_test_file(tmp_path / "secret" / "creds.ts", path_policy=policy)


def test_read_nonexistent_file(tmp_path):
    policy = PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[],
        readable_paths=[tmp_path / "tests"],
    )
    with pytest.raises(FileNotFoundError):
        read_test_file(tmp_path / "tests" / "missing.spec.ts", path_policy=policy)


def test_read_utf8_content(tmp_path):
    content = 'test("unicode: éàü", () => {});\n'
    test_dir = tmp_path / "tests"
    _write(test_dir / "unicode.spec.ts", content)

    policy = PathPolicy(
        project_root=tmp_path,
        test_dirs=[test_dir],
        patchable_paths=[],
        readable_paths=[test_dir],
    )
    result = read_test_file(test_dir / "unicode.spec.ts", path_policy=policy)
    assert "é" in result
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_et_reader.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.existing_tests.reader'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/existing_tests/reader.py`:

```python
"""Read test file contents with PathPolicy enforcement."""

from __future__ import annotations

from pathlib import Path

from e2e_agent.policies import PathPolicy


def read_test_file(path: Path, *, path_policy: PathPolicy) -> str:
    """Read a test file after verifying it is within readable_paths."""
    path_policy.assert_readable(path)
    return path.read_text(encoding="utf-8")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_et_reader.py -v`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/existing_tests/reader.py tests/test_et_reader.py
git commit -m "feat: add test file reader with PathPolicy enforcement"
```

---

### Task 8: Coverage loader

**Files:**
- Create: `e2e_agent/existing_tests/coverage.py`
- Create: `tests/test_et_coverage.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_et_coverage.py`:

```python
"""Tests for coverage loading from KnowledgeStore."""

from e2e_agent.enums import EntryKind
from e2e_agent.existing_tests.coverage import load_coverage
from e2e_agent.existing_tests.types import CoverageEntry


def test_load_coverage_from_store(knowledge_store):
    payload = {
        "routes": [
            {"route": "/login", "test_files": ["tests/login.spec.ts"], "assertions": 5},
            {
                "route": "/dashboard",
                "test_files": ["tests/dash.spec.ts", "tests/dash-nav.spec.ts"],
                "assertions": 12,
            },
        ]
    }
    knowledge_store.put(EntryKind.COVERAGE_MAP, "coverage_map", "abc123", payload)

    result = load_coverage(knowledge_store)
    assert len(result) == 2
    assert isinstance(result[0], CoverageEntry)
    login = next(r for r in result if r.route == "/login")
    assert login.test_files == ["tests/login.spec.ts"]
    assert login.assertions == 5


def test_load_coverage_no_store():
    result = load_coverage(None)
    assert result == []


def test_load_coverage_no_entry(knowledge_store):
    result = load_coverage(knowledge_store)
    assert result == []


def test_load_coverage_malformed_payload(knowledge_store):
    knowledge_store.put(
        EntryKind.COVERAGE_MAP, "coverage_map", "xyz", {"not_routes": "bad data"}
    )

    result = load_coverage(knowledge_store)
    assert result == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_et_coverage.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.existing_tests.coverage'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/existing_tests/coverage.py`:

```python
"""Load coverage data from the KnowledgeStore coverage_map."""

from __future__ import annotations

from e2e_agent.enums import EntryKind
from e2e_agent.existing_tests.types import CoverageEntry
from e2e_agent.knowledge.store import KnowledgeStore


def load_coverage(store: KnowledgeStore | None) -> list[CoverageEntry]:
    """Load coverage entries from the KnowledgeStore.

    Returns an empty list if the store is None, no coverage_map entry exists,
    or the store raises an exception.
    """
    if store is None:
        return []

    try:
        entry = store.get(EntryKind.COVERAGE_MAP, "coverage_map")
    except Exception:
        return []
    if entry is None:
        return []

    routes = entry.payload.get("routes", [])
    if not isinstance(routes, list):
        return []

    results: list[CoverageEntry] = []
    for item in routes:
        if not isinstance(item, dict) or "route" not in item:
            continue
        results.append(
            CoverageEntry(
                route=item["route"],
                test_files=item.get("test_files", []),
                assertions=item.get("assertions", 0),
            )
        )
    return results
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_et_coverage.py -v`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/existing_tests/coverage.py tests/test_et_coverage.py
git commit -m "feat: add coverage loader from KnowledgeStore"
```

---

### Task 9: Convention extractor

**Files:**
- Create: `e2e_agent/existing_tests/conventions.py`
- Create: `tests/test_et_conventions.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_et_conventions.py`:

```python
"""Tests for convention extraction from existing test files."""

from pathlib import Path

from e2e_agent.existing_tests.conventions import extract_conventions
from e2e_agent.existing_tests.types import ConventionReport


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


SAMPLE_TEST = """\
import { test, expect } from '@playwright/test';

test('should login successfully', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('textbox', { name: 'Email' }).fill('user@test.com');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page).toHaveURL('/dashboard');
  await expect(page.getByText('Welcome')).toBeVisible();
});
"""

CUSTOM_FIXTURE_TEST = """\
import { test } from './fixtures';
import { expect } from '@playwright/test';

test('should show profile', async ({ authenticatedPage }) => {
  await authenticatedPage.goto('/profile');
  await expect(authenticatedPage.getByTestId('profile-name')).toContainText('John');
});
"""


def test_extract_import_patterns(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert "@playwright/test" in report.import_patterns


def test_extract_selector_patterns(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert "getByRole" in report.selector_patterns
    assert "getByText" in report.selector_patterns


def test_extract_assertion_styles(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert "toHaveURL" in report.assertion_styles
    assert "toBeVisible" in report.assertion_styles


def test_extract_custom_fixtures(tmp_path):
    _write(tmp_path / "profile.spec.ts", CUSTOM_FIXTURE_TEST)

    report = extract_conventions(tmp_path)
    assert report.has_custom_fixtures is True
    assert "./fixtures" in report.import_patterns


def test_extract_testid_pattern(tmp_path):
    _write(tmp_path / "profile.spec.ts", CUSTOM_FIXTURE_TEST)

    report = extract_conventions(tmp_path)
    assert "getByTestId" in report.selector_patterns


def test_naming_pattern_kebab(tmp_path):
    _write(tmp_path / "user-login.spec.ts", SAMPLE_TEST)
    _write(tmp_path / "user-signup.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert report.naming_pattern == "kebab-case"


def test_naming_pattern_snake(tmp_path):
    _write(tmp_path / "user_login.spec.ts", SAMPLE_TEST)
    _write(tmp_path / "user_signup.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert report.naming_pattern == "snake_case"


def test_naming_pattern_single_word(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert report.naming_pattern in ("kebab-case", "flat")


def test_support_dir_detection(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)
    _write(tmp_path / "support" / "fixtures.ts", "export const test = base.extend({});")

    report = extract_conventions(tmp_path)
    assert report.has_support_dir is True


def test_auth_setup_detection(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)
    _write(tmp_path / "support" / "auth.ts", "export async function login() {}")

    report = extract_conventions(tmp_path)
    assert report.has_auth_setup is True


def test_empty_dir(tmp_path):
    report = extract_conventions(tmp_path)
    assert report.sample_count == 0
    assert report.import_patterns == []
    assert report.naming_pattern == "flat"


def test_max_sample_limit(tmp_path):
    for i in range(10):
        _write(tmp_path / f"test{i}.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path, max_sample=3)
    assert report.sample_count == 3


def test_assertion_style_tocontaintext(tmp_path):
    _write(tmp_path / "profile.spec.ts", CUSTOM_FIXTURE_TEST)

    report = extract_conventions(tmp_path)
    assert "toContainText" in report.assertion_styles


def test_fixture_names_extracted(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert "page" in report.fixture_names


def test_custom_fixture_names(tmp_path):
    _write(tmp_path / "profile.spec.ts", CUSTOM_FIXTURE_TEST)

    report = extract_conventions(tmp_path)
    assert "authenticatedPage" in report.fixture_names
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_et_conventions.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.existing_tests.conventions'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/existing_tests/conventions.py`:

```python
"""Extract naming/selector/assertion conventions from existing test files."""

from __future__ import annotations

import re
from pathlib import Path

from e2e_agent.existing_tests.scanner import DEFAULT_PATTERNS, list_test_files
from e2e_agent.existing_tests.types import ConventionReport

_IMPORT_RE = re.compile(r"""from\s+['"](.+?)['"]""")
_SELECTOR_RE = re.compile(
    r"(getByRole|getByText|getByTestId|getByLabel|getByPlaceholder|getByAltText|locator)\s*\("
)
_ASSERT_RE = re.compile(
    r"\.(toHaveURL|toBeVisible|toBeHidden|toHaveText|toContainText|toBeTruthy|"
    r"toHaveCount|toHaveValue|toBeChecked|toBeEnabled|toBeDisabled|toHaveAttribute|"
    r"toHaveClass|toHaveCSS|toHaveId|toHaveScreenshot|toMatchSnapshot)\s*\("
)
_EXTEND_RE = re.compile(r"\.extend\s*[<(]")
_FIXTURE_PARAM_RE = re.compile(r"async\s*\(\s*\{([^}]+)\}\s*\)")


def extract_conventions(
    test_dir: Path,
    *,
    max_sample: int = 10,
) -> ConventionReport:
    """Analyze existing test files for patterns the Author should follow."""
    files = list_test_files(test_dir)
    sampled = files[:max_sample]

    import_set: set[str] = set()
    selector_set: set[str] = set()
    assert_set: set[str] = set()
    fixture_set: set[str] = set()
    has_custom_fixtures = False
    filenames: list[str] = []

    for info in sampled:
        p = Path(info.path)
        filenames.append(p.stem.replace(".spec", "").replace(".test", ""))
        try:
            content = p.read_text(encoding="utf-8")
        except OSError:
            continue

        for m in _IMPORT_RE.finditer(content):
            import_set.add(m.group(1))
        for m in _SELECTOR_RE.finditer(content):
            selector_set.add(m.group(1))
        for m in _ASSERT_RE.finditer(content):
            assert_set.add(m.group(1))
        for m in _FIXTURE_PARAM_RE.finditer(content):
            for name in m.group(1).split(","):
                name = name.strip()
                if name:
                    fixture_set.add(name)
        if _EXTEND_RE.search(content):
            has_custom_fixtures = True

    support_dir = test_dir / "support"
    has_support = support_dir.is_dir()
    has_auth = (support_dir / "auth.ts").is_file() or (support_dir / "auth.js").is_file()

    return ConventionReport(
        import_patterns=sorted(import_set),
        fixture_names=sorted(fixture_set),
        naming_pattern=_detect_naming(filenames),
        assertion_styles=sorted(assert_set),
        selector_patterns=sorted(selector_set),
        sample_count=len(sampled),
        has_support_dir=has_support,
        has_auth_setup=has_auth,
        has_custom_fixtures=has_custom_fixtures,
    )


def _detect_naming(stems: list[str]) -> str:
    if not stems:
        return "flat"
    kebab = sum(1 for s in stems if "-" in s)
    snake = sum(1 for s in stems if "_" in s)
    camel = sum(1 for s in stems if re.search(r"[a-z][A-Z]", s))
    if kebab == 0 and snake == 0 and camel == 0:
        return "flat"
    if kebab >= snake and kebab >= camel:
        return "kebab-case"
    if snake >= camel:
        return "snake_case"
    return "camelCase"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_et_conventions.py -v`
Expected: All 14 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/existing_tests/conventions.py tests/test_et_conventions.py
git commit -m "feat: add convention extractor for existing test files"
```

---

### Task 10: Existing tests tool handlers + registration

**Files:**
- Create: `e2e_agent/existing_tests/handlers.py`
- Create: `tests/test_et_handlers.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_et_handlers.py`:

```python
"""Tests for existing_tests tool handler functions and registration."""

from pathlib import Path

import pytest

from e2e_agent.enums import EntryKind, ToolGroup
from e2e_agent.events import EventBus
from e2e_agent.existing_tests.handlers import (
    et_conventions,
    et_coverage,
    et_list,
    et_read,
    register_existing_tests_tools,
)
from e2e_agent.policies import NetworkPolicy, PathPolicy
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry
from e2e_agent.types import KnowledgeEntry


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _make_ctx(tmp_path: Path, *, store=None, config=None) -> ToolContext:
    test_dir = tmp_path / "tests"
    test_dir.mkdir(exist_ok=True)
    return ToolContext(
        project_root=tmp_path,
        path_policy=PathPolicy(
            project_root=tmp_path,
            test_dirs=[test_dir],
            patchable_paths=[],
            readable_paths=[tmp_path],
        ),
        network_policy=NetworkPolicy(
            base_url="http://localhost:3000",
            allow_domains=[],
            deny_domains=[],
        ),
        bus=EventBus(job_id="test-job"),
        store=store,
        config=config,
    )


async def test_et_list(tmp_path):
    _write(tmp_path / "tests" / "login.spec.ts", 'test("login", () => {});')
    _write(tmp_path / "tests" / "signup.spec.ts", 'test("signup", () => {});')

    ctx = _make_ctx(tmp_path)
    result = await et_list(ctx)
    assert result.ok is True
    assert len(result.value) == 2


async def test_et_list_empty(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await et_list(ctx)
    assert result.ok is True
    assert result.value == []


async def test_et_read(tmp_path):
    content = 'import { test } from "@playwright/test";\n'
    _write(tmp_path / "tests" / "a.spec.ts", content)

    ctx = _make_ctx(tmp_path)
    result = await et_read(ctx, path="tests/a.spec.ts")
    assert result.ok is True
    assert result.value == content


async def test_et_read_absolute_path(tmp_path):
    content = 'test("abs", () => {});\n'
    _write(tmp_path / "tests" / "abs.spec.ts", content)

    ctx = _make_ctx(tmp_path)
    result = await et_read(ctx, path=str(tmp_path / "tests" / "abs.spec.ts"))
    assert result.ok is True
    assert result.value == content


async def test_et_read_not_found(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await et_read(ctx, path="tests/missing.spec.ts")
    assert result.ok is False


async def test_et_coverage(tmp_path, knowledge_store):
    knowledge_store.put(
        EntryKind.COVERAGE_MAP,
        "coverage_map",
        "abc",
        {"routes": [{"route": "/login", "test_files": ["tests/login.spec.ts"], "assertions": 3}]},
    )

    ctx = _make_ctx(tmp_path, store=knowledge_store)
    result = await et_coverage(ctx)
    assert result.ok is True
    assert len(result.value) == 1


async def test_et_coverage_no_store(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await et_coverage(ctx)
    assert result.ok is True
    assert result.value == []


async def test_et_conventions(tmp_path):
    _write(
        tmp_path / "tests" / "login.spec.ts",
        'import { test, expect } from \'@playwright/test\';\n'
        'test("login", async ({ page }) => {\n'
        '  await page.getByRole("button").click();\n'
        '  await expect(page).toHaveURL("/dashboard");\n'
        "});\n",
    )

    ctx = _make_ctx(tmp_path)
    result = await et_conventions(ctx)
    assert result.ok is True
    assert result.value.sample_count == 1
    assert "@playwright/test" in result.value.import_patterns


def test_register_existing_tests_tools():
    registry = ToolRegistry()
    register_existing_tests_tools(registry)

    tools = registry.list_group(ToolGroup.EXISTING_TESTS)
    names = sorted(t.name for t in tools)
    assert names == ["conventions", "coverage", "list", "read"]


def test_et_list_read_only():
    td = et_list._tool_def
    assert td.read_only is True


def test_et_read_read_only():
    td = et_read._tool_def
    assert td.read_only is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_et_handlers.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.existing_tests.handlers'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/existing_tests/handlers.py`:

```python
"""Tool handlers for the existing_tests.* tool group (spec section 6.3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from e2e_agent.enums import ErrorKind, ToolGroup
from e2e_agent.existing_tests.conventions import extract_conventions
from e2e_agent.existing_tests.coverage import load_coverage
from e2e_agent.existing_tests.reader import read_test_file
from e2e_agent.existing_tests.scanner import list_test_files
from e2e_agent.existing_tests.types import ConventionReport
from e2e_agent.exceptions import PathPolicyViolation
from e2e_agent.tools.registry import ToolDef, ToolRegistry, tool_def
from e2e_agent.types import ToolResult


def _test_dir(ctx: Any) -> Path:
    """Resolve the test directory from config or PathPolicy."""
    if ctx.config is not None and hasattr(ctx.config, "test_dir"):
        return ctx.project_root / ctx.config.test_dir
    if ctx.path_policy.test_dirs:
        return ctx.path_policy.test_dirs[0]
    return ctx.project_root / "tests"


@tool_def(
    "list",
    ToolGroup.EXISTING_TESTS,
    timeout_s=5.0,
    description="List existing test files in the test directory",
    read_only=True,
)
async def et_list(ctx: Any) -> ToolResult:
    """Scan test directory for existing Playwright test files."""
    test_dir = _test_dir(ctx)
    if not test_dir.is_dir():
        return ToolResult(ok=True, value=[])
    files = list_test_files(test_dir)
    return ToolResult(ok=True, value=files)


@tool_def(
    "read",
    ToolGroup.EXISTING_TESTS,
    timeout_s=5.0,
    description="Read the contents of an existing test file",
    read_only=True,
)
async def et_read(ctx: Any, *, path: str) -> ToolResult:
    """Read a test file's contents with PathPolicy enforcement."""
    p = Path(path)
    if not p.is_absolute():
        p = ctx.project_root / p
    try:
        content = read_test_file(p, path_policy=ctx.path_policy)
    except PathPolicyViolation as exc:
        return ToolResult(ok=False, error=str(exc), error_kind=ErrorKind.FORBIDDEN)
    except FileNotFoundError:
        return ToolResult(
            ok=False,
            error=f"File not found: {path}",
            error_kind=ErrorKind.NOT_FOUND,
        )
    return ToolResult(ok=True, value=content)


@tool_def(
    "coverage",
    ToolGroup.EXISTING_TESTS,
    timeout_s=5.0,
    description="Load test coverage data from the KnowledgeStore",
    read_only=True,
)
async def et_coverage(ctx: Any) -> ToolResult:
    """Load coverage entries from the KnowledgeStore coverage_map."""
    entries = load_coverage(ctx.store)
    return ToolResult(ok=True, value=entries)


@tool_def(
    "conventions",
    ToolGroup.EXISTING_TESTS,
    timeout_s=5.0,
    description="Extract conventions from existing test files",
    read_only=True,
)
async def et_conventions(ctx: Any) -> ToolResult:
    """Analyze existing test files for naming, selector, and assertion patterns."""
    test_dir = _test_dir(ctx)
    if not test_dir.is_dir():
        return ToolResult(
            ok=True,
            value=ConventionReport(
                import_patterns=[],
                fixture_names=[],
                naming_pattern="flat",
                assertion_styles=[],
                selector_patterns=[],
                sample_count=0,
            ),
        )
    report = extract_conventions(test_dir)
    return ToolResult(ok=True, value=report)


def register_existing_tests_tools(registry: ToolRegistry) -> None:
    """Register real existing_tests.* tool implementations."""
    for fn in [et_list, et_read, et_coverage, et_conventions]:
        registry.register(fn._tool_def)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_et_handlers.py -v`
Expected: All 12 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/existing_tests/handlers.py tests/test_et_handlers.py
git commit -m "feat: add existing_tests tool handlers and registration"
```

---

### Task 11: stubs skip_groups + conftest fixtures

**Files:**
- Modify: `e2e_agent/tools/stubs.py`
- Modify: `tests/conftest.py`

- [ ] **Step 1: Write the failing tests for stubs skip_groups**

Add to existing tests or verify inline. The key behavior: `register_p1_tools(registry, skip_groups={ToolGroup.PLAYWRIGHT_RUNNER})` should not register any `playwright_runner.*` tools.

Create or extend a test — since `tests/test_tool_stubs.py` likely exists, add these tests. If the test file doesn't exist, check existing test patterns. The tests should be:

```python
# Add to the appropriate test file (tests/test_tool_stubs.py or similar)

from e2e_agent.enums import ToolGroup
from e2e_agent.tools.registry import ToolRegistry
from e2e_agent.tools.stubs import register_p1_tools


def test_register_p1_tools_skip_groups():
    registry = ToolRegistry()
    register_p1_tools(registry, skip_groups={ToolGroup.PLAYWRIGHT_RUNNER})

    runner_tools = registry.list_group(ToolGroup.PLAYWRIGHT_RUNNER)
    assert runner_tools == []

    browser_tools = registry.list_group(ToolGroup.BROWSER)
    assert len(browser_tools) > 0


def test_register_p1_tools_skip_multiple_groups():
    registry = ToolRegistry()
    register_p1_tools(
        registry,
        skip_groups={ToolGroup.PLAYWRIGHT_RUNNER, ToolGroup.EXISTING_TESTS},
    )

    runner_tools = registry.list_group(ToolGroup.PLAYWRIGHT_RUNNER)
    assert runner_tools == []
    et_tools = registry.list_group(ToolGroup.EXISTING_TESTS)
    assert et_tools == []

    browser_tools = registry.list_group(ToolGroup.BROWSER)
    assert len(browser_tools) > 0


def test_register_p1_tools_no_skip():
    registry = ToolRegistry()
    register_p1_tools(registry)

    runner_tools = registry.list_group(ToolGroup.PLAYWRIGHT_RUNNER)
    assert len(runner_tools) == 3
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_stubs.py -v -k "skip_groups"`
Expected: FAIL (TypeError because `skip_groups` is not yet a parameter)

- [ ] **Step 3: Modify stubs.py**

In `e2e_agent/tools/stubs.py`, change `register_p1_tools` to accept `skip_groups`:

Change:
```python
def register_p1_tools(registry: ToolRegistry) -> None:
    """Register all P1 tool stubs into a ToolRegistry."""
    for stub in P1_TOOL_STUBS:
        registry.register(stub)
```

To:
```python
def register_p1_tools(
    registry: ToolRegistry,
    *,
    skip_groups: set[ToolGroup] | None = None,
) -> None:
    """Register P1 tool stubs into a ToolRegistry.

    Tools whose group is in skip_groups are skipped, allowing callers
    to register real implementations for those groups separately.
    """
    for stub in P1_TOOL_STUBS:
        if skip_groups and stub.group in skip_groups:
            continue
        registry.register(stub)
```

- [ ] **Step 4: Add sample_test_dir fixture to conftest.py**

Add to `tests/conftest.py`:

```python
@pytest.fixture
def sample_test_dir(tmp_path: Path) -> Path:
    """Create a test directory with sample Playwright test files."""
    test_dir = tmp_path / "tests"
    test_dir.mkdir()

    (test_dir / "login.spec.ts").write_text(
        'import { test, expect } from "@playwright/test";\n'
        'test("should login", async ({ page }) => {\n'
        '  await page.goto("/login");\n'
        '  await page.getByRole("button", { name: "Sign in" }).click();\n'
        '  await expect(page).toHaveURL("/dashboard");\n'
        "});\n",
        encoding="utf-8",
    )

    (test_dir / "checkout.spec.ts").write_text(
        'import { test, expect } from "@playwright/test";\n'
        'test("should complete checkout", async ({ page }) => {\n'
        '  await page.goto("/checkout");\n'
        '  await page.getByTestId("pay-button").click();\n'
        '  await expect(page.getByText("Order confirmed")).toBeVisible();\n'
        "});\n",
        encoding="utf-8",
    )

    support = test_dir / "support"
    support.mkdir()
    (support / "fixtures.ts").write_text(
        'import { test as base } from "@playwright/test";\n'
        "export const test = base.extend({});\n",
        encoding="utf-8",
    )

    return test_dir
```

- [ ] **Step 5: Run all tests to verify**

Run: `pytest tests/test_tool_stubs.py -v && pytest -q`
Expected: All tests PASS including existing stubs tests

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/tools/stubs.py tests/conftest.py tests/test_tool_stubs.py
git commit -m "feat: add skip_groups to register_p1_tools and sample_test_dir fixture"
```

---

### Task 12: Runner integration tests

**Files:**
- Create: `tests/test_runner_integration.py`
- Modify: `e2e_agent/runner/__init__.py`

- [ ] **Step 1: Write integration tests**

Create `tests/test_runner_integration.py`:

```python
"""Integration tests for the runner pipeline: parse -> convert -> tool registration."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import ToolGroup
from e2e_agent.events import EventBus
from e2e_agent.policies import NetworkPolicy, PathPolicy
from e2e_agent.runner import (
    ParsedResult,
    PlaywrightOutput,
    TestSuite,
    output_to_run_result,
    parse_json_report,
    register_runner_tools,
    run_spec,
)
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry, call_tool
from e2e_agent.tools.stubs import register_p1_tools


def test_parse_and_convert_pipeline():
    """Full pipeline: JSON string -> TestSuite -> RunResult."""
    report_json = json.dumps(
        {
            "config": {},
            "suites": [
                {
                    "title": "flow.spec.ts",
                    "file": "tests/flow.spec.ts",
                    "specs": [
                        {
                            "title": "complete flow",
                            "ok": True,
                            "line": 3,
                            "tests": [
                                {
                                    "projectName": "chromium",
                                    "results": [
                                        {
                                            "status": "passed",
                                            "duration": 2500,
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

    suite = parse_json_report(report_json)
    assert suite is not None
    assert suite.passed == 1

    output = PlaywrightOutput(exit_code=0, stdout=report_json, stderr="", duration_ms=3000)
    run_result = output_to_run_result(output, suite)
    assert isinstance(run_result, RunResult)
    assert run_result.status == "passed"
    assert run_result.duration_ms == 3000


def test_failed_pipeline_with_artifacts():
    """Failed test with screenshot attachment flows through to RunResult."""
    report_json = json.dumps(
        {
            "config": {},
            "suites": [
                {
                    "title": "broken.spec.ts",
                    "file": "tests/broken.spec.ts",
                    "specs": [
                        {
                            "title": "broken test",
                            "ok": False,
                            "line": 3,
                            "tests": [
                                {
                                    "projectName": "chromium",
                                    "results": [
                                        {
                                            "status": "failed",
                                            "duration": 5000,
                                            "errors": [
                                                {"message": "Locator not found", "stack": "at line 5"}
                                            ],
                                            "attachments": [
                                                {
                                                    "name": "screenshot",
                                                    "contentType": "image/png",
                                                    "path": "results/fail.png",
                                                },
                                                {
                                                    "name": "trace",
                                                    "contentType": "application/zip",
                                                    "path": "results/trace.zip",
                                                },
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

    suite = parse_json_report(report_json)
    assert suite is not None
    assert suite.failed == 1
    assert suite.results[0].error_message == "Locator not found"

    output = PlaywrightOutput(exit_code=1, stdout=report_json, stderr="", duration_ms=6000)
    run_result = output_to_run_result(output, suite)
    assert run_result.status == "failed"
    assert run_result.screenshot_paths == ["results/fail.png"]
    assert run_result.trace_path == "results/trace.zip"


def test_registry_with_real_runner_tools():
    """Real runner tools + stubs for other groups coexist without conflicts."""
    registry = ToolRegistry()
    register_runner_tools(registry)
    register_p1_tools(registry, skip_groups={ToolGroup.PLAYWRIGHT_RUNNER})

    runner_tools = registry.list_group(ToolGroup.PLAYWRIGHT_RUNNER)
    assert len(runner_tools) == 3
    names = sorted(t.name for t in runner_tools)
    assert names == ["parse_result", "run", "update_snapshots"]

    browser_tools = registry.list_group(ToolGroup.BROWSER)
    assert len(browser_tools) > 0


@patch("e2e_agent.runner.handlers.run_spec")
@patch("e2e_agent.runner.handlers.parse_json_report")
async def test_call_tool_runner_run(mock_parse, mock_run, tmp_path):
    """call_tool with a real runner_run ToolDef works end-to-end."""
    from e2e_agent.runner.handlers import runner_run
    from e2e_agent.runner.types import PlaywrightOutput, TestSuite

    mock_run.return_value = PlaywrightOutput(
        exit_code=0, stdout='{"suites": []}', stderr="", duration_ms=1000
    )
    mock_parse.return_value = TestSuite(file="t.spec.ts", results=[], total=0, passed=0)

    ctx = ToolContext(
        project_root=tmp_path,
        path_policy=PathPolicy(
            project_root=tmp_path, test_dirs=[], patchable_paths=[], readable_paths=[]
        ),
        network_policy=NetworkPolicy(
            base_url="http://localhost:3000", allow_domains=[], deny_domains=[]
        ),
        bus=EventBus(job_id="test"),
    )

    result = await call_tool(runner_run._tool_def, ctx, spec_path="test.spec.ts")
    assert result.ok is True
    assert result.value.status == "passed"
    assert result.duration_ms > 0
    assert result.tool_version == 1
```

- [ ] **Step 2: Update runner __init__.py exports**

Update `e2e_agent/runner/__init__.py`:

```python
"""Playwright runner: subprocess execution, JSON parsing, tool handlers."""

from e2e_agent.runner.executor import run_spec
from e2e_agent.runner.handlers import (
    register_runner_tools,
    runner_parse_result,
    runner_run,
    runner_update_snapshots,
)
from e2e_agent.runner.parser import output_to_run_result, parse_json_report
from e2e_agent.runner.types import ParsedResult, PlaywrightOutput, TestSuite

__all__ = [
    "ParsedResult",
    "PlaywrightOutput",
    "TestSuite",
    "output_to_run_result",
    "parse_json_report",
    "register_runner_tools",
    "run_spec",
    "runner_parse_result",
    "runner_run",
    "runner_update_snapshots",
]
```

- [ ] **Step 3: Run integration tests**

Run: `pytest tests/test_runner_integration.py -v`
Expected: All 4 tests PASS

- [ ] **Step 4: Commit**

```bash
git add e2e_agent/runner/__init__.py tests/test_runner_integration.py
git commit -m "test: add Runner integration tests and package exports"
```

---

### Task 13: Existing tests integration tests

**Files:**
- Create: `tests/test_et_integration.py`
- Modify: `e2e_agent/existing_tests/__init__.py`

- [ ] **Step 1: Write integration tests**

Create `tests/test_et_integration.py`:

```python
"""Integration tests for the existing_tests pipeline: scan -> read -> coverage -> conventions."""

from pathlib import Path

import pytest

from e2e_agent.enums import EntryKind, ToolGroup
from e2e_agent.events import EventBus
from e2e_agent.existing_tests import (
    ConventionReport,
    CoverageEntry,
    TestFileInfo,
    extract_conventions,
    list_test_files,
    load_coverage,
    read_test_file,
    register_existing_tests_tools,
)
from e2e_agent.existing_tests.handlers import et_conventions, et_list, et_read
from e2e_agent.policies import NetworkPolicy, PathPolicy
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry, call_tool
from e2e_agent.tools.stubs import register_p1_tools
from e2e_agent.types import KnowledgeEntry


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


FULL_TEST_FILE = """\
import { test, expect } from '@playwright/test';

test.describe('login flow', () => {
  test('should login with valid credentials', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel('Email').fill('user@example.com');
    await page.getByLabel('Password').fill('password123');
    await page.getByRole('button', { name: 'Sign in' }).click();
    await expect(page).toHaveURL('/dashboard');
    await expect(page.getByText('Welcome back')).toBeVisible();
  });

  test('should show error for invalid credentials', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel('Email').fill('bad@example.com');
    await page.getByRole('button', { name: 'Sign in' }).click();
    await expect(page.getByText('Invalid credentials')).toBeVisible();
  });
});
"""


def test_scan_read_pipeline(tmp_path):
    """Scan for files, then read each one -- full pipeline."""
    test_dir = tmp_path / "tests"
    _write(test_dir / "login.spec.ts", FULL_TEST_FILE)
    _write(test_dir / "signup.spec.ts", 'test("signup", () => {});\n')

    files = list_test_files(test_dir)
    assert len(files) == 2

    policy = PathPolicy(
        project_root=tmp_path,
        test_dirs=[test_dir],
        patchable_paths=[],
        readable_paths=[test_dir],
    )
    for info in files:
        content = read_test_file(Path(info.path), path_policy=policy)
        assert len(content) > 0


def test_conventions_pipeline(tmp_path):
    """Convention extraction from realistic test files."""
    test_dir = tmp_path / "tests"
    _write(test_dir / "login-flow.spec.ts", FULL_TEST_FILE)
    _write(test_dir / "checkout-flow.spec.ts", FULL_TEST_FILE)

    report = extract_conventions(test_dir)
    assert isinstance(report, ConventionReport)
    assert report.sample_count == 2
    assert report.naming_pattern == "kebab-case"
    assert "@playwright/test" in report.import_patterns
    assert "getByRole" in report.selector_patterns
    assert "getByLabel" in report.selector_patterns
    assert "getByText" in report.selector_patterns
    assert "toHaveURL" in report.assertion_styles
    assert "toBeVisible" in report.assertion_styles


def test_coverage_pipeline(knowledge_store):
    """Coverage loading from a populated KnowledgeStore."""
    knowledge_store.put(
        EntryKind.COVERAGE_MAP,
        "coverage_map",
        "test123",
        {
            "routes": [
                {"route": "/login", "test_files": ["tests/login.spec.ts"], "assertions": 8},
                {"route": "/signup", "test_files": ["tests/signup.spec.ts"], "assertions": 4},
            ]
        },
    )

    entries = load_coverage(knowledge_store)
    assert len(entries) == 2
    assert all(isinstance(e, CoverageEntry) for e in entries)
    total_assertions = sum(e.assertions for e in entries)
    assert total_assertions == 12


def test_registry_with_real_existing_tests_tools():
    """Real existing_tests tools + stubs coexist."""
    registry = ToolRegistry()
    register_existing_tests_tools(registry)
    register_p1_tools(registry, skip_groups={ToolGroup.EXISTING_TESTS})

    et_tools = registry.list_group(ToolGroup.EXISTING_TESTS)
    assert len(et_tools) == 4
    names = sorted(t.name for t in et_tools)
    assert names == ["conventions", "coverage", "list", "read"]

    source_tools = registry.list_group(ToolGroup.SOURCE)
    assert len(source_tools) > 0


async def test_call_tool_et_list(tmp_path):
    """call_tool with a real et_list ToolDef works end-to-end."""
    test_dir = tmp_path / "tests"
    _write(test_dir / "a.spec.ts", 'test("a", () => {});\n')

    ctx = ToolContext(
        project_root=tmp_path,
        path_policy=PathPolicy(
            project_root=tmp_path,
            test_dirs=[test_dir],
            patchable_paths=[],
            readable_paths=[tmp_path],
        ),
        network_policy=NetworkPolicy(
            base_url="http://localhost:3000", allow_domains=[], deny_domains=[]
        ),
        bus=EventBus(job_id="test"),
    )

    result = await call_tool(et_list._tool_def, ctx)
    assert result.ok is True
    assert len(result.value) == 1
    assert result.duration_ms >= 0


async def test_full_tool_pipeline(tmp_path, sample_test_dir):
    """List -> read -> conventions through tool handlers."""
    ctx = ToolContext(
        project_root=sample_test_dir.parent,
        path_policy=PathPolicy(
            project_root=sample_test_dir.parent,
            test_dirs=[sample_test_dir],
            patchable_paths=[],
            readable_paths=[sample_test_dir.parent],
        ),
        network_policy=NetworkPolicy(
            base_url="http://localhost:3000", allow_domains=[], deny_domains=[]
        ),
        bus=EventBus(job_id="test"),
    )

    list_result = await call_tool(et_list._tool_def, ctx)
    assert list_result.ok is True
    assert len(list_result.value) == 2

    for info in list_result.value:
        read_result = await call_tool(et_read._tool_def, ctx, path=info.relative_path)
        assert read_result.ok is True
        assert len(read_result.value) > 0

    conv_result = await call_tool(et_conventions._tool_def, ctx)
    assert conv_result.ok is True
    assert conv_result.value.sample_count == 2
```

- [ ] **Step 2: Update existing_tests __init__.py exports**

Update `e2e_agent/existing_tests/__init__.py`:

```python
"""Existing tests: scan, read, coverage, and convention extraction."""

from e2e_agent.existing_tests.conventions import extract_conventions
from e2e_agent.existing_tests.coverage import load_coverage
from e2e_agent.existing_tests.handlers import (
    et_conventions,
    et_coverage,
    et_list,
    et_read,
    register_existing_tests_tools,
)
from e2e_agent.existing_tests.reader import read_test_file
from e2e_agent.existing_tests.scanner import list_test_files
from e2e_agent.existing_tests.types import ConventionReport, CoverageEntry, TestFileInfo

__all__ = [
    "ConventionReport",
    "CoverageEntry",
    "TestFileInfo",
    "et_conventions",
    "et_coverage",
    "et_list",
    "et_read",
    "extract_conventions",
    "list_test_files",
    "load_coverage",
    "read_test_file",
    "register_existing_tests_tools",
]
```

- [ ] **Step 3: Run integration tests**

Run: `pytest tests/test_et_integration.py -v`
Expected: All 7 tests PASS

- [ ] **Step 4: Run full test suite and lint**

Run: `pytest -q && ruff check . && ruff format --check .`
Expected: All tests PASS, no lint errors, formatting clean

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/existing_tests/__init__.py tests/test_et_integration.py
git commit -m "test: add existing_tests integration tests and package exports"
```
