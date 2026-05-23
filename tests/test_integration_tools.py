"""Integration tests for tool registry P1 completeness and permissions."""

import pytest

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.permissions import (
    DEFAULT_TIMEOUTS,
    P1_ACTIVE_GROUPS,
    ROLE_TOOL_MATRIX,
    is_tool_allowed,
    tools_for_role,
)
from e2e_agent.tools.registry import ToolRegistry
from e2e_agent.tools.stubs import P1_TOOL_STUBS, register_p1_tools


@pytest.fixture()
def p1_registry() -> ToolRegistry:
    """Fresh ToolRegistry with all P1 stubs registered."""
    registry = ToolRegistry()
    register_p1_tools(registry)
    return registry


class TestP1ToolRegistration:
    """All P1 tools register without errors and are queryable."""

    def test_register_all_p1_stubs(self, p1_registry: ToolRegistry) -> None:
        all_tools = p1_registry.list_all()
        assert len(all_tools) == len(P1_TOOL_STUBS)

    def test_all_p1_groups_have_at_least_one_tool(self, p1_registry: ToolRegistry) -> None:
        for group in P1_ACTIVE_GROUPS:
            tools = p1_registry.list_group(group)
            assert len(tools) >= 1, f"Group {group} has no registered tools"

    def test_no_vision_or_audit_tools_in_p1(self, p1_registry: ToolRegistry) -> None:
        assert len(p1_registry.list_group(ToolGroup.VISION)) == 0
        assert len(p1_registry.list_group(ToolGroup.AUDIT)) == 0
        assert ToolGroup.VISION not in P1_ACTIVE_GROUPS
        assert ToolGroup.AUDIT not in P1_ACTIVE_GROUPS

    def test_all_stubs_have_positive_timeouts(self) -> None:
        for stub in P1_TOOL_STUBS:
            assert stub.timeout_s > 0, f"{stub.qualified_name} has no timeout"

    def test_each_stub_reachable_by_qualified_name(self, p1_registry: ToolRegistry) -> None:
        for stub in P1_TOOL_STUBS:
            found = p1_registry.get(stub.qualified_name)
            assert found is stub


class TestRoleToolMatrix:
    """Each subagent role gets the correct tools per spec section 6.4."""

    def test_coordinator_gets_human_only(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.COORDINATOR, p1_registry)
        groups = {t.group for t in tools}
        assert groups == {ToolGroup.HUMAN}

    def test_explorer_gets_read_only_groups(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.EXPLORER, p1_registry)
        groups = {t.group for t in tools}
        expected = {
            ToolGroup.BROWSER,
            ToolGroup.CDP,
            ToolGroup.SOURCE,
            ToolGroup.EXISTING_TESTS,
            ToolGroup.SELECTORS,
        }
        assert groups == expected

    def test_author_gets_fs_selectors_validation(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.AUTHOR, p1_registry)
        groups = {t.group for t in tools}
        assert ToolGroup.FS in groups
        assert ToolGroup.SELECTORS in groups
        assert ToolGroup.VALIDATION in groups
        assert ToolGroup.EXISTING_TESTS in groups
        assert ToolGroup.SOURCE in groups

    def test_debugger_gets_runner_and_cdp(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.DEBUGGER, p1_registry)
        groups = {t.group for t in tools}
        assert ToolGroup.PLAYWRIGHT_RUNNER in groups
        assert ToolGroup.CDP in groups
        assert ToolGroup.FS in groups
        assert ToolGroup.BROWSER in groups
        assert ToolGroup.SELECTORS in groups
        # AUDIT is in the matrix but NOT in P1_ACTIVE_GROUPS, so filtered out
        assert ToolGroup.AUDIT not in groups

    def test_author_source_restricted_to_read_grep(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.AUTHOR, p1_registry)
        source_tools = [t for t in tools if t.group == ToolGroup.SOURCE]
        names = {t.name for t in source_tools}
        assert names == {"read", "grep"}

    def test_debugger_browser_restricted_subset(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.DEBUGGER, p1_registry)
        browser_tools = [t for t in tools if t.group == ToolGroup.BROWSER]
        names = {t.name for t in browser_tools}
        assert names == {"snapshot", "screenshot", "wait"}

    def test_debugger_selectors_restricted_to_resolve(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.DEBUGGER, p1_registry)
        selector_tools = [t for t in tools if t.group == ToolGroup.SELECTORS]
        names = {t.name for t in selector_tools}
        assert names == {"resolve"}

    def test_author_fs_restricted_subset(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.AUTHOR, p1_registry)
        fs_tools = [t for t in tools if t.group == ToolGroup.FS]
        names = {t.name for t in fs_tools}
        assert names == {"write_spec", "diff", "read"}


class TestToolIsolation:
    """No role can access tools outside its allowed groups."""

    @pytest.mark.parametrize("role", list(SubagentRole))
    def test_no_tools_from_disallowed_groups(
        self, role: SubagentRole, p1_registry: ToolRegistry
    ) -> None:
        allowed_groups = set(ROLE_TOOL_MATRIX.get(role, {}).keys()) & P1_ACTIVE_GROUPS
        tools = tools_for_role(role, p1_registry)
        for tool in tools:
            assert tool.group in allowed_groups, (
                f"Role {role} got tool {tool.qualified_name} from disallowed group {tool.group}"
            )

    def test_is_tool_allowed_rejects_unknown_group(self, p1_registry: ToolRegistry) -> None:
        # Explorer should not get FS tools
        fs_tool = p1_registry.get("fs.write_spec")
        assert not is_tool_allowed(SubagentRole.EXPLORER, fs_tool)

    def test_is_tool_allowed_rejects_restricted_name(self, p1_registry: ToolRegistry) -> None:
        # Author can only read/grep in SOURCE, not routes
        source_routes = p1_registry.get("source.routes")
        assert not is_tool_allowed(SubagentRole.AUTHOR, source_routes)


class TestDefaultTimeouts:
    """Every P1 active group has a default timeout."""

    def test_all_active_groups_have_timeout(self) -> None:
        for group in P1_ACTIVE_GROUPS:
            assert group in DEFAULT_TIMEOUTS, f"No default timeout for {group}"
            assert DEFAULT_TIMEOUTS[group] > 0
