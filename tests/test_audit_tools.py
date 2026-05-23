"""Tests for audit tool stubs and P2 active groups."""

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.permissions import P2_ACTIVE_GROUPS, tools_for_role
from e2e_agent.tools.registry import ToolRegistry
from e2e_agent.tools.stubs import AUDIT_TOOL_STUBS, register_audit_tools, register_p1_tools

# --- AUDIT_TOOL_STUBS ---


def test_audit_stubs_count():
    assert len(AUDIT_TOOL_STUBS) == 3


def test_audit_stubs_names():
    names = {s.name for s in AUDIT_TOOL_STUBS}
    assert names == {"a11y_axe", "visual_baseline", "lighthouse"}


def test_audit_stubs_group():
    for stub in AUDIT_TOOL_STUBS:
        assert stub.group == ToolGroup.AUDIT


def test_audit_stubs_timeout():
    for stub in AUDIT_TOOL_STUBS:
        assert stub.timeout_s == 120.0


def test_audit_stubs_not_implemented():
    import pytest

    for stub in AUDIT_TOOL_STUBS:
        with pytest.raises(NotImplementedError):
            stub.handler(None)


# --- register_audit_tools ---


def test_register_audit_tools():
    registry = ToolRegistry()
    register_audit_tools(registry)
    audit_tools = registry.list_group(ToolGroup.AUDIT)
    assert len(audit_tools) == 3


def test_register_audit_tools_with_p1():
    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    all_tools = registry.list_all()
    audit_count = sum(1 for t in all_tools if t.group == ToolGroup.AUDIT)
    assert audit_count == 3


# --- P2_ACTIVE_GROUPS ---


def test_p2_active_groups_includes_audit():
    assert ToolGroup.AUDIT in P2_ACTIVE_GROUPS


def test_p2_active_groups_superset_of_p1():
    from e2e_agent.tools.permissions import P1_ACTIVE_GROUPS

    assert P1_ACTIVE_GROUPS.issubset(P2_ACTIVE_GROUPS)


# --- Debugger sees audit tools with P2 groups ---


def test_debugger_sees_audit_tools_with_p2_groups():
    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    debugger_tools = tools_for_role(SubagentRole.DEBUGGER, registry, active_groups=P2_ACTIVE_GROUPS)
    audit_names = {t.name for t in debugger_tools if t.group == ToolGroup.AUDIT}
    assert audit_names == {"a11y_axe", "visual_baseline", "lighthouse"}


def test_debugger_no_audit_tools_with_p1_groups():
    from e2e_agent.tools.permissions import P1_ACTIVE_GROUPS

    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    debugger_tools = tools_for_role(SubagentRole.DEBUGGER, registry, active_groups=P1_ACTIVE_GROUPS)
    audit_names = {t.name for t in debugger_tools if t.group == ToolGroup.AUDIT}
    assert audit_names == set()


def test_author_no_audit_tools():
    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    author_tools = tools_for_role(SubagentRole.AUTHOR, registry, active_groups=P2_ACTIVE_GROUPS)
    audit_names = {t.name for t in author_tools if t.group == ToolGroup.AUDIT}
    assert audit_names == set()


def test_explorer_no_audit_tools():
    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    explorer_tools = tools_for_role(SubagentRole.EXPLORER, registry, active_groups=P2_ACTIVE_GROUPS)
    audit_names = {t.name for t in explorer_tools if t.group == ToolGroup.AUDIT}
    assert audit_names == set()
