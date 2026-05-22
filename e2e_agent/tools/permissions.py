"""Role-tool permission matrix and filtering (spec section 6.3, 6.4)."""

from __future__ import annotations

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.registry import ToolDef, ToolRegistry  # noqa: F401 — ToolRegistry for Task 8

# None means all tools in the group are allowed.
# A set means only the named tools are allowed.
# Group absent from the dict means no access.
ROLE_TOOL_MATRIX: dict[SubagentRole, dict[ToolGroup, set[str] | None]] = {
    SubagentRole.COORDINATOR: {
        ToolGroup.HUMAN: None,
    },
    SubagentRole.EXPLORER: {
        ToolGroup.BROWSER: None,
        ToolGroup.CDP: None,
        ToolGroup.SOURCE: None,
        ToolGroup.EXISTING_TESTS: None,
        ToolGroup.SELECTORS: None,
    },
    SubagentRole.AUTHOR: {
        ToolGroup.SOURCE: {"read", "grep"},
        ToolGroup.EXISTING_TESTS: {"read", "conventions"},
        ToolGroup.FS: {"write_spec", "diff", "read"},
        ToolGroup.SELECTORS: None,
        ToolGroup.VALIDATION: None,
    },
    SubagentRole.DEBUGGER: {
        ToolGroup.BROWSER: {"snapshot", "screenshot", "wait"},
        ToolGroup.CDP: None,
        ToolGroup.FS: {"read", "patch"},
        ToolGroup.PLAYWRIGHT_RUNNER: None,
        ToolGroup.SELECTORS: {"resolve"},
        ToolGroup.AUDIT: {"a11y_axe", "visual_baseline", "lighthouse"},
    },
}

P1_ACTIVE_GROUPS: frozenset[ToolGroup] = frozenset(
    {
        ToolGroup.BROWSER,
        ToolGroup.CDP,
        ToolGroup.SOURCE,
        ToolGroup.EXISTING_TESTS,
        ToolGroup.FS,
        ToolGroup.PLAYWRIGHT_RUNNER,
        ToolGroup.SELECTORS,
        ToolGroup.VALIDATION,
        ToolGroup.HUMAN,
    }
)

DEFAULT_TIMEOUTS: dict[ToolGroup, float] = {
    ToolGroup.BROWSER: 30.0,
    ToolGroup.CDP: 30.0,
    ToolGroup.SOURCE: 5.0,
    ToolGroup.EXISTING_TESTS: 5.0,
    ToolGroup.FS: 5.0,
    ToolGroup.PLAYWRIGHT_RUNNER: 60.0,
    ToolGroup.SELECTORS: 5.0,
    ToolGroup.VISION: 30.0,
    ToolGroup.HUMAN: 300.0,
    ToolGroup.VALIDATION: 60.0,
    ToolGroup.AUDIT: 120.0,
}


def is_tool_allowed(role: SubagentRole, tool: ToolDef) -> bool:
    """Check whether a specific tool is permitted for a subagent role."""
    role_perms = ROLE_TOOL_MATRIX.get(role, {})
    if tool.group not in role_perms:
        return False
    allowed = role_perms[tool.group]
    if allowed is None:
        return True
    return tool.name in allowed
