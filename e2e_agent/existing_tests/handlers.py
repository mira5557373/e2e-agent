"""Tool handlers for the existing_tests.* tool group (spec section 6.3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from e2e_agent.enums import ErrorKind, ToolGroup
from e2e_agent.exceptions import PathPolicyViolation
from e2e_agent.existing_tests.conventions import extract_conventions
from e2e_agent.existing_tests.coverage import load_coverage
from e2e_agent.existing_tests.reader import read_test_file
from e2e_agent.existing_tests.scanner import list_test_files
from e2e_agent.existing_tests.types import ConventionReport
from e2e_agent.tools.registry import ToolRegistry, tool_def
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
