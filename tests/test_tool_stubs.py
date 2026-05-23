"""Tests for P1 tool stub registrations."""

import pytest

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.permissions import P1_ACTIVE_GROUPS, tools_for_role
from e2e_agent.tools.registry import ToolDef, ToolRegistry
from e2e_agent.tools.stubs import P1_TOOL_STUBS, register_p1_tools


def test_p1_stubs_browser_group():
    browser = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.BROWSER]
    names = {s.name for s in browser}
    expected = {
        "navigate",
        "click",
        "fill",
        "press_key",
        "select_option",
        "snapshot",
        "screenshot",
        "wait",
        "evaluate",
    }
    assert names == expected


def test_p1_stubs_browser_read_only_flags():
    browser = {s.name: s for s in P1_TOOL_STUBS if s.group == ToolGroup.BROWSER}
    assert browser["snapshot"].read_only is True
    assert browser["screenshot"].read_only is True
    assert browser["wait"].read_only is True
    assert browser["navigate"].read_only is False
    assert browser["click"].read_only is False


def test_p1_stubs_browser_timeout():
    browser = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.BROWSER]
    for stub in browser:
        assert stub.timeout_s == 30.0


def test_p1_stubs_cdp_group():
    cdp = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.CDP]
    names = {s.name for s in cdp}
    assert names == {"console", "network", "exceptions"}
    for stub in cdp:
        assert stub.read_only is True


def test_p1_stubs_source_group():
    source = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.SOURCE]
    names = {s.name for s in source}
    expected = {"routes", "components", "endpoints", "schemas", "read", "grep"}
    assert names == expected
    for stub in source:
        assert stub.read_only is True
        assert stub.timeout_s == 5.0


def test_p1_stubs_register_all():
    reg = ToolRegistry()
    register_p1_tools(reg)
    assert len(reg.list_all()) == len(P1_TOOL_STUBS)


def test_p1_stubs_all_callable():
    for stub in P1_TOOL_STUBS:
        assert callable(stub.handler)


def test_p1_stubs_handler_raises_not_implemented():
    stub = P1_TOOL_STUBS[0]
    with pytest.raises(NotImplementedError, match=stub.qualified_name):
        stub.handler(None)


def test_p1_stubs_existing_tests_group():
    et = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.EXISTING_TESTS]
    names = {s.name for s in et}
    assert names == {"list", "read", "coverage", "conventions"}
    for stub in et:
        assert stub.read_only is True


def test_p1_stubs_fs_group():
    fs = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.FS]
    names = {s.name for s in fs}
    assert names == {"write_spec", "patch", "diff", "read"}
    read_only = {s.name for s in fs if s.read_only}
    assert read_only == {"diff", "read"}


def test_p1_stubs_playwright_runner_group():
    pr = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.PLAYWRIGHT_RUNNER]
    names = {s.name for s in pr}
    assert names == {"run", "parse_result", "update_snapshots"}
    assert pr[0].timeout_s == 60.0  # run has 60s timeout


def test_p1_stubs_selectors_group():
    sel = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.SELECTORS]
    names = {s.name for s in sel}
    assert names == {"resolve", "prefer_role", "prefer_testid", "score"}


def test_p1_stubs_validation_group():
    val = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.VALIDATION]
    names = {s.name for s in val}
    assert names == {"typecheck", "lint"}


def test_p1_stubs_human_group():
    human = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.HUMAN]
    assert len(human) == 2
    names = {s.name for s in human}
    assert names == {"confirm", "choose"}
    for s in human:
        assert s.timeout_s == 300.0


def test_p1_stubs_total_count():
    assert len(P1_TOOL_STUBS) == 37


def test_p1_stubs_no_vision_or_audit():
    groups = {s.group for s in P1_TOOL_STUBS}
    assert ToolGroup.VISION not in groups
    assert ToolGroup.AUDIT not in groups


def test_p1_absent_groups_not_in_tools_for_role():
    """Vision and audit tools are absent in P1 — tools_for_role never returns them."""
    reg = ToolRegistry()
    register_p1_tools(reg)
    for role in SubagentRole:
        tools = tools_for_role(role, reg, active_groups=P1_ACTIVE_GROUPS)
        groups = {t.group for t in tools}
        assert ToolGroup.VISION not in groups, f"{role} returned vision tools"
        assert ToolGroup.AUDIT not in groups, f"{role} returned audit tools"


def test_p1_absent_groups_rejected_by_active_filter():
    """Even if audit/vision tools are registered, active_groups filters them out."""
    reg = ToolRegistry()
    register_p1_tools(reg)
    # Manually add an audit tool to simulate P2 registration
    reg.register(ToolDef(name="a11y_axe", group=ToolGroup.AUDIT, handler=lambda ctx: None))
    # With P1 active groups, audit should be excluded
    tools = tools_for_role(SubagentRole.DEBUGGER, reg, active_groups=P1_ACTIVE_GROUPS)
    qnames = {t.qualified_name for t in tools}
    assert "audit.a11y_axe" not in qnames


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


def test_p1_absent_groups_allowed_with_expanded_active():
    """In P2+ with expanded active groups, audit tools ARE returned for Debugger."""
    reg = ToolRegistry()
    register_p1_tools(reg)
    reg.register(ToolDef(name="a11y_axe", group=ToolGroup.AUDIT, handler=lambda ctx: None))
    p2_groups = P1_ACTIVE_GROUPS | {ToolGroup.AUDIT, ToolGroup.VISION}
    tools = tools_for_role(SubagentRole.DEBUGGER, reg, active_groups=p2_groups)
    qnames = {t.qualified_name for t in tools}
    assert "audit.a11y_axe" in qnames


def test_human_choose_stub_registered():
    from e2e_agent.enums import ToolGroup
    from e2e_agent.tools.registry import ToolRegistry
    from e2e_agent.tools.stubs import register_p1_tools

    registry = ToolRegistry()
    register_p1_tools(registry)
    td = registry.get("human.choose")
    assert td.group == ToolGroup.HUMAN
    assert td.timeout_s == 300.0
    assert td.name == "choose"
