"""Repair mode: apply failure-specific fixes and generate unified diffs (spec section 5.2)."""

from __future__ import annotations

import difflib
import re

from e2e_agent.author.types import AuthorConfig, RepairContext
from e2e_agent.enums import FailureKind


def apply_failure_fix(
    content: str,
    repair: RepairContext,
    config: AuthorConfig,
) -> str:
    """Apply a deterministic fix to spec content based on the failure classification."""
    kind = repair.failure.kind
    if kind == FailureKind.TIMING:
        return _add_wait_calls(content)
    if kind in (
        FailureKind.SELECTOR_NOT_FOUND,
        FailureKind.SELECTOR_AMBIGUOUS,
        FailureKind.SELECTOR_OBSOLETE,
    ):
        return _fallback_selectors(content)
    if kind == FailureKind.AUTH_INVALID:
        return _add_auth_setup(content)
    if kind == FailureKind.TIMEOUT:
        return _increase_timeout(content)
    if kind == FailureKind.NETWORK_TIMEOUT:
        return _add_network_wait(content)
    if kind == FailureKind.COMPILE_ERROR:
        return _fix_compile_error(content, repair.feedback)
    return content


def generate_repair_diff(existing: str, repaired: str, path: str) -> str:
    """Generate a unified diff between existing and repaired spec content."""
    return "".join(
        difflib.unified_diff(
            existing.splitlines(keepends=True),
            repaired.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        )
    )


def _add_wait_calls(content: str) -> str:
    """Insert waitForLoadState after goto and before click actions."""
    lines = content.split("\n")
    result: list[str] = []
    for line in lines:
        if re.match(r"(\s+)await page\.goto\(", line):
            result.append(line)
            indent = len(line) - len(line.lstrip())
            result.append(" " * indent + "await page.waitForLoadState('networkidle');")
        elif re.match(r"(\s+)await.*\.click\(", line):
            indent = len(line) - len(line.lstrip())
            result.append(" " * indent + "await page.waitForLoadState('domcontentloaded');")
            result.append(line)
        else:
            result.append(line)
    return "\n".join(result)


def _fallback_selectors(content: str) -> str:
    """Replace role/label selectors with testid selectors as fallback."""
    content = re.sub(
        r"page\.getByLabel\(/([\w -]+)/i\)",
        lambda m: f"page.getByTestId('{m.group(1).strip().lower().replace(' ', '-')}')",
        content,
    )
    content = re.sub(
        r"page\.getByRole\('button',\s*\{\s*name:\s*/([^/]+)/i\s*\}\)",
        lambda m: (
            f"page.getByTestId('{m.group(1).strip().lower().replace(' ', '-').split('|')[0]}-btn')"
        ),
        content,
    )
    return content


def _add_auth_setup(content: str) -> str:
    """Add auth fixture import."""
    if "import { login }" not in content:
        content = "import { login } from '../support/auth';\n" + content
    return content


def _increase_timeout(content: str) -> str:
    """Add test timeout configuration inside the describe block."""
    if "test.setTimeout" not in content:
        lines = content.split("\n")
        result: list[str] = []
        for line in lines:
            result.append(line)
            if "test.describe(" in line and line.rstrip().endswith("{"):
                result.append("  test.setTimeout(60_000);")
                result.append("")
        content = "\n".join(result)
    return content


def _add_network_wait(content: str) -> str:
    """Insert waitForLoadState('networkidle') after goto calls for network timeout fixes."""
    lines = content.split("\n")
    result: list[str] = []
    for line in lines:
        if re.match(r"(\s+)await page\.goto\(", line):
            result.append(line)
            indent = len(line) - len(line.lstrip())
            result.append(" " * indent + "await page.waitForLoadState('networkidle');")
        else:
            result.append(line)
    return "\n".join(result)


def _fix_compile_error(content: str, feedback: list[str]) -> str:
    """Attempt to fix TypeScript compile errors based on feedback messages."""
    if not feedback:
        return content
    for msg in feedback:
        if "not assignable to type" in msg and ": number" in content:
            content = re.sub(r":\s*number\s*=", ": string | null =", content)
    return content
