"""Fix proposer: generates patches for classified failures (spec section 5.3).

Each failure kind maps to a deterministic code transformation applied to the spec content.
"""

from __future__ import annotations

import difflib
import re

from e2e_agent.debugger.types import FixProposal
from e2e_agent.enums import FailureKind
from e2e_agent.types import ClassifiedFailure


def propose_fix(
    classification: ClassifiedFailure,
    spec_content: str,
    spec_path: str,
) -> FixProposal:
    """Propose a fix for a classified failure. Returns FixProposal with diff + patched content."""
    kind = classification.kind
    if kind == FailureKind.SELECTOR_NOT_FOUND:
        patched = _fix_selector_not_found(spec_content)
        desc = "swap label/role selectors to testid fallback"
    elif kind == FailureKind.SELECTOR_AMBIGUOUS:
        patched = _fix_selector_ambiguous(spec_content)
        desc = "add .first() to disambiguate strict-mode selectors"
    elif kind == FailureKind.TIMING:
        patched = _fix_timing(spec_content)
        desc = "add waitForLoadState calls after navigation and before actions"
    elif kind == FailureKind.TIMEOUT:
        patched = _fix_timeout(spec_content)
        desc = "increase test timeout with test.setTimeout"
    else:
        return FixProposal(
            diff="",
            description=f"no auto-fix available for {kind.value}",
            target_kind=kind,
            patched_content=spec_content,
        )

    diff = _generate_diff(spec_content, patched, spec_path)
    return FixProposal(
        diff=diff,
        description=desc,
        target_kind=kind,
        patched_content=patched,
    )


def _fix_selector_not_found(content: str) -> str:
    """Swap getByLabel/getByRole selectors to getByTestId fallback."""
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


def _fix_selector_ambiguous(content: str) -> str:
    """Add .first() after ambiguous selectors before action methods."""
    content = re.sub(
        r"(page\.getBy(?:Role|Label|Text|Placeholder|AltText|Title)\([^)]+\))"
        r"(?<!\.first\(\))(\.(?:click|fill|check|uncheck|press)\()",
        r"\1.first()\2",
        content,
    )
    return content


def _fix_timing(content: str) -> str:
    """Insert waitForLoadState after goto and before click actions."""
    lines = content.split("\n")
    result: list[str] = []
    for i, line in enumerate(lines):
        if re.match(r"(\s+)await page\.goto\(", line):
            result.append(line)
            indent = len(line) - len(line.lstrip())
            wait_line = " " * indent + "await page.waitForLoadState('networkidle');"
            # Check if next line is already a waitForLoadState
            next_line = lines[i + 1] if i + 1 < len(lines) else ""
            if "waitForLoadState('networkidle')" not in next_line:
                result.append(wait_line)
        elif re.match(r"(\s+)await.*\.click\(", line):
            indent = len(line) - len(line.lstrip())
            wait_line = " " * indent + "await page.waitForLoadState('domcontentloaded');"
            # Check if previous result line is already a waitForLoadState
            prev_line = result[-1] if result else ""
            if "waitForLoadState('domcontentloaded')" not in prev_line:
                result.append(wait_line)
            result.append(line)
        else:
            result.append(line)
    return "\n".join(result)


def _fix_timeout(content: str) -> str:
    """Add test.setTimeout inside the describe block."""
    if "test.setTimeout" not in content:
        lines = content.split("\n")
        result: list[str] = []
        for line in lines:
            result.append(line)
            if "test.describe(" in line and line.rstrip().endswith("{"):
                indent = len(line) - len(line.lstrip())
                child_indent = " " * (indent + 2)
                result.append(f"{child_indent}test.setTimeout(60_000);")
                result.append("")
        return "\n".join(result)
    return content


def _generate_diff(old: str, new: str, path: str) -> str:
    """Generate a unified diff between old and new spec content."""
    return "".join(
        difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        )
    )
