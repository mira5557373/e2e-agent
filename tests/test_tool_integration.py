"""End-to-end integration tests for the tool surface."""

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools import (
    ToolContext,
    ToolRegistry,
    call_tool,
    is_tool_allowed,
    register_p1_tools,
    tools_for_role,
)
from e2e_agent.tools.context import ToolContext as ToolContextDirect
from e2e_agent.types import ToolResult


async def test_full_pipeline(tool_context: ToolContext):
    """Register stubs -> filter by role -> call a tool -> get ToolResult."""
    reg = ToolRegistry()
    register_p1_tools(reg)

    explorer_tools = tools_for_role(SubagentRole.EXPLORER, reg)
    assert len(explorer_tools) > 0

    source_read = reg.get("source.read")
    assert is_tool_allowed(SubagentRole.EXPLORER, source_read) is True

    result = await call_tool(source_read, tool_context)
    assert isinstance(result, ToolResult)
    assert result.ok is False
    assert "not yet implemented" in result.error
    assert result.correlation_id == "test-corr-001"


async def test_author_cannot_call_browser(tool_context: ToolContext):
    reg = ToolRegistry()
    register_p1_tools(reg)

    author_tools = tools_for_role(SubagentRole.AUTHOR, reg)
    browser_tools = [t for t in author_tools if t.group == ToolGroup.BROWSER]
    assert browser_tools == []


async def test_debugger_browser_read_only(tool_context: ToolContext):
    reg = ToolRegistry()
    register_p1_tools(reg)

    debugger_tools = tools_for_role(SubagentRole.DEBUGGER, reg)
    browser_tools = [t for t in debugger_tools if t.group == ToolGroup.BROWSER]
    names = {t.name for t in browser_tools}
    assert names == {"snapshot", "screenshot", "wait"}


async def test_all_p1_stubs_registered_and_callable(tool_context: ToolContext):
    """Verify all 37 P1 stubs can be registered and dispatched."""
    reg = ToolRegistry()
    register_p1_tools(reg)

    all_tools = reg.list_all()
    assert len(all_tools) == 37

    for td in all_tools:
        result = await call_tool(td, tool_context)
        assert isinstance(result, ToolResult)
        assert result.ok is False
        assert result.tool_version == 1


def test_per_role_tool_counts():
    """Verify expected tool counts per role against spec section 6.3 matrix."""
    reg = ToolRegistry()
    register_p1_tools(reg)
    explorer = tools_for_role(SubagentRole.EXPLORER, reg)
    author = tools_for_role(SubagentRole.AUTHOR, reg)
    debugger = tools_for_role(SubagentRole.DEBUGGER, reg)
    coordinator = tools_for_role(SubagentRole.COORDINATOR, reg)
    # Explorer: 9 browser + 3 cdp + 6 source + 4 existing_tests + 4 selectors = 26
    assert len(explorer) == 26
    # Author: 2 source + 2 existing_tests + 3 fs + 4 selectors + 2 validation = 13
    assert len(author) == 13
    # Debugger: 3 browser(read) + 3 cdp + 2 fs + 3 playwright_runner + 1 selectors = 12
    # (audit absent in P1, so 0 audit)
    assert len(debugger) == 12
    # Coordinator: 2 human (confirm + choose)
    assert len(coordinator) == 2


def test_package_exports():
    """Verify all public symbols are importable from the package."""
    from e2e_agent.tools import (  # noqa: F811
        DEFAULT_TIMEOUTS,
        P1_ACTIVE_GROUPS,  # noqa: F401
        P1_TOOL_STUBS,
        ROLE_TOOL_MATRIX,  # noqa: F401
        ToolContext,
        ToolDef,  # noqa: F401
        ToolRegistry,  # noqa: F401
        call_tool,  # noqa: F401
        is_tool_allowed,  # noqa: F401
        register_p1_tools,  # noqa: F401
        tool_def,  # noqa: F401
        tools_for_role,  # noqa: F401
    )

    assert ToolRegistry is not None
    assert len(P1_TOOL_STUBS) == 37
    assert len(DEFAULT_TIMEOUTS) == 11
    assert ToolContext is ToolContextDirect
