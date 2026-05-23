"""P2 tool registry completeness and role-tool matrix integration tests.

Verifies P2_ACTIVE_GROUPS includes AUDIT, audit tool stubs register
correctly, and the Debugger role gains audit tools under P2 groups.
"""

from __future__ import annotations

import pytest

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.permissions import (
    DEFAULT_TIMEOUTS,
    P1_ACTIVE_GROUPS,
    P2_ACTIVE_GROUPS,
    ROLE_TOOL_MATRIX,
    tools_for_role,
)
from e2e_agent.tools.registry import ToolRegistry
from e2e_agent.tools.stubs import (
    AUDIT_TOOL_STUBS,
    P1_TOOL_STUBS,
    register_audit_tools,
    register_p1_tools,
)


@pytest.fixture()
def p2_registry() -> ToolRegistry:
    """ToolRegistry with P1 + P2 (audit) stubs registered."""
    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    return registry


class TestP2ActiveGroups:
    """P2_ACTIVE_GROUPS extends P1 with AUDIT."""

    def test_p2_includes_all_p1_groups(self):
        assert P1_ACTIVE_GROUPS.issubset(P2_ACTIVE_GROUPS)

    def test_p2_adds_audit_group(self):
        assert ToolGroup.AUDIT in P2_ACTIVE_GROUPS
        assert ToolGroup.AUDIT not in P1_ACTIVE_GROUPS

    def test_audit_has_default_timeout(self):
        assert ToolGroup.AUDIT in DEFAULT_TIMEOUTS
        assert DEFAULT_TIMEOUTS[ToolGroup.AUDIT] > 0

    def test_vision_has_default_timeout(self):
        assert ToolGroup.VISION in DEFAULT_TIMEOUTS
        assert DEFAULT_TIMEOUTS[ToolGroup.VISION] > 0


class TestP2AuditToolRegistration:
    """Audit tool stubs register alongside P1 tools."""

    def test_audit_stubs_defined(self):
        assert len(AUDIT_TOOL_STUBS) == 3
        names = {s.name for s in AUDIT_TOOL_STUBS}
        assert names == {"a11y_axe", "visual_baseline", "lighthouse"}

    def test_audit_stubs_all_in_audit_group(self):
        for stub in AUDIT_TOOL_STUBS:
            assert stub.group == ToolGroup.AUDIT

    def test_register_audit_tools(self, p2_registry):
        audit_tools = p2_registry.list_group(ToolGroup.AUDIT)
        assert len(audit_tools) == 3
        names = {t.name for t in audit_tools}
        assert names == {"a11y_axe", "visual_baseline", "lighthouse"}

    def test_p1_tools_coexist_with_audit(self, p2_registry):
        all_tools = p2_registry.list_all()
        assert len(all_tools) == len(P1_TOOL_STUBS) + len(AUDIT_TOOL_STUBS)

    def test_p1_tools_still_queryable(self, p2_registry):
        assert p2_registry.get("browser.navigate") is not None
        assert p2_registry.get("source.routes") is not None
        assert p2_registry.get("playwright_runner.run") is not None


class TestP2RoleToolMatrix:
    """Debugger gains audit tools under P2_ACTIVE_GROUPS."""

    def test_debugger_gets_audit_tools_with_p2_groups(self, p2_registry):
        tools = tools_for_role(SubagentRole.DEBUGGER, p2_registry, active_groups=P2_ACTIVE_GROUPS)
        groups = {t.group for t in tools}
        assert ToolGroup.AUDIT in groups

    def test_debugger_audit_restricted_to_expected_names(self, p2_registry):
        tools = tools_for_role(SubagentRole.DEBUGGER, p2_registry, active_groups=P2_ACTIVE_GROUPS)
        audit_tools = [t for t in tools if t.group == ToolGroup.AUDIT]
        names = {t.name for t in audit_tools}
        assert names == {"a11y_axe", "visual_baseline", "lighthouse"}

    def test_explorer_still_no_audit_tools(self, p2_registry):
        tools = tools_for_role(SubagentRole.EXPLORER, p2_registry, active_groups=P2_ACTIVE_GROUPS)
        groups = {t.group for t in tools}
        assert ToolGroup.AUDIT not in groups

    def test_author_still_no_audit_tools(self, p2_registry):
        tools = tools_for_role(SubagentRole.AUTHOR, p2_registry, active_groups=P2_ACTIVE_GROUPS)
        groups = {t.group for t in tools}
        assert ToolGroup.AUDIT not in groups

    @pytest.mark.parametrize("role", list(SubagentRole))
    def test_no_tools_from_disallowed_groups_p2(
        self, role: SubagentRole, p2_registry: ToolRegistry
    ):
        allowed_groups = set(ROLE_TOOL_MATRIX.get(role, {}).keys()) & P2_ACTIVE_GROUPS
        tools = tools_for_role(role, p2_registry, active_groups=P2_ACTIVE_GROUPS)
        for tool in tools:
            assert tool.group in allowed_groups, (
                f"Role {role} got tool {tool.qualified_name} from disallowed group {tool.group}"
            )
