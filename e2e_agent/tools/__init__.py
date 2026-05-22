"""Tool surface: registry, context, permissions, and P1 stubs (spec section 6)."""

from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.permissions import (
    DEFAULT_TIMEOUTS,
    P1_ACTIVE_GROUPS,
    ROLE_TOOL_MATRIX,
    is_tool_allowed,
    tools_for_role,
)
from e2e_agent.tools.registry import ToolDef, ToolRegistry, call_tool, tool_def
from e2e_agent.tools.stubs import P1_TOOL_STUBS, register_p1_tools

__all__ = [
    "DEFAULT_TIMEOUTS",
    "P1_ACTIVE_GROUPS",
    "P1_TOOL_STUBS",
    "ROLE_TOOL_MATRIX",
    "ToolContext",
    "ToolDef",
    "ToolRegistry",
    "call_tool",
    "is_tool_allowed",
    "register_p1_tools",
    "tool_def",
    "tools_for_role",
]
