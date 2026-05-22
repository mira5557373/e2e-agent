"""Tests for role-tool permission matrix and filtering."""

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.permissions import (
    DEFAULT_TIMEOUTS,
    P1_ACTIVE_GROUPS,
    ROLE_TOOL_MATRIX,
    is_tool_allowed,
    tools_for_role,
)
from e2e_agent.tools.registry import ToolDef, ToolRegistry


def _noop(ctx, **kw):
    return None


def _td(name: str, group: ToolGroup) -> ToolDef:
    return ToolDef(name=name, group=group, handler=_noop)


# --- Matrix structure ---


def test_matrix_has_all_four_roles():
    assert set(ROLE_TOOL_MATRIX.keys()) == {
        SubagentRole.COORDINATOR,
        SubagentRole.EXPLORER,
        SubagentRole.AUTHOR,
        SubagentRole.DEBUGGER,
    }


def test_p1_active_groups_excludes_vision_and_audit():
    assert ToolGroup.VISION not in P1_ACTIVE_GROUPS
    assert ToolGroup.AUDIT not in P1_ACTIVE_GROUPS


def test_p1_active_groups_includes_9_groups():
    expected = {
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
    assert expected == P1_ACTIVE_GROUPS


def test_default_timeouts_has_all_groups():
    assert set(DEFAULT_TIMEOUTS.keys()) == set(ToolGroup)


def test_default_timeout_values():
    assert DEFAULT_TIMEOUTS[ToolGroup.FS] == 5.0
    assert DEFAULT_TIMEOUTS[ToolGroup.SOURCE] == 5.0
    assert DEFAULT_TIMEOUTS[ToolGroup.BROWSER] == 30.0
    assert DEFAULT_TIMEOUTS[ToolGroup.PLAYWRIGHT_RUNNER] == 60.0


# --- Explorer permissions ---


def test_explorer_has_all_browser_tools():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("navigate", ToolGroup.BROWSER)) is True
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("click", ToolGroup.BROWSER)) is True
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("snapshot", ToolGroup.BROWSER)) is True


def test_explorer_has_cdp():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("console", ToolGroup.CDP)) is True
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("network", ToolGroup.CDP)) is True


def test_explorer_has_source():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("routes", ToolGroup.SOURCE)) is True
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("read", ToolGroup.SOURCE)) is True


def test_explorer_has_existing_tests():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("list", ToolGroup.EXISTING_TESTS)) is True


def test_explorer_has_selectors():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("resolve", ToolGroup.SELECTORS)) is True


def test_explorer_denied_fs():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("write_spec", ToolGroup.FS)) is False


def test_explorer_denied_playwright_runner():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("run", ToolGroup.PLAYWRIGHT_RUNNER)) is False


# --- Author permissions ---


def test_author_has_source_read_grep_only():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("read", ToolGroup.SOURCE)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("grep", ToolGroup.SOURCE)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("routes", ToolGroup.SOURCE)) is False
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("components", ToolGroup.SOURCE)) is False


def test_author_has_existing_tests_read_conventions():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("read", ToolGroup.EXISTING_TESTS)) is True
    assert (
        is_tool_allowed(SubagentRole.AUTHOR, _td("conventions", ToolGroup.EXISTING_TESTS)) is True
    )
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("list", ToolGroup.EXISTING_TESTS)) is False


def test_author_has_fs_write_spec_diff_read():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("write_spec", ToolGroup.FS)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("diff", ToolGroup.FS)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("read", ToolGroup.FS)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("patch", ToolGroup.FS)) is False


def test_author_has_all_selectors():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("resolve", ToolGroup.SELECTORS)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("prefer_role", ToolGroup.SELECTORS)) is True


def test_author_has_validation():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("typecheck", ToolGroup.VALIDATION)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("lint", ToolGroup.VALIDATION)) is True


def test_author_denied_browser():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("navigate", ToolGroup.BROWSER)) is False


# --- Debugger permissions ---


def test_debugger_has_browser_read_only():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("snapshot", ToolGroup.BROWSER)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("screenshot", ToolGroup.BROWSER)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("wait", ToolGroup.BROWSER)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("navigate", ToolGroup.BROWSER)) is False
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("click", ToolGroup.BROWSER)) is False


def test_debugger_has_cdp():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("console", ToolGroup.CDP)) is True


def test_debugger_has_fs_read_patch():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("read", ToolGroup.FS)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("patch", ToolGroup.FS)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("write_spec", ToolGroup.FS)) is False


def test_debugger_has_playwright_runner():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("run", ToolGroup.PLAYWRIGHT_RUNNER)) is True


def test_debugger_has_selectors_resolve_only():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("resolve", ToolGroup.SELECTORS)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("prefer_role", ToolGroup.SELECTORS)) is False


def test_debugger_has_audit():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("a11y_axe", ToolGroup.AUDIT)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("visual_baseline", ToolGroup.AUDIT)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("lighthouse", ToolGroup.AUDIT)) is True


def test_debugger_denied_validation():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("typecheck", ToolGroup.VALIDATION)) is False


# --- Coordinator permissions ---


def test_coordinator_has_human_confirm():
    assert is_tool_allowed(SubagentRole.COORDINATOR, _td("confirm", ToolGroup.HUMAN)) is True


def test_coordinator_denied_browser():
    assert is_tool_allowed(SubagentRole.COORDINATOR, _td("navigate", ToolGroup.BROWSER)) is False


# --- tools_for_role filtering ---


def _populated_registry() -> ToolRegistry:
    """Registry with one tool per group for filtering tests."""
    reg = ToolRegistry()
    for name, group in [
        ("navigate", ToolGroup.BROWSER),
        ("snapshot", ToolGroup.BROWSER),
        ("console", ToolGroup.CDP),
        ("routes", ToolGroup.SOURCE),
        ("read", ToolGroup.SOURCE),
        ("grep", ToolGroup.SOURCE),
        ("list", ToolGroup.EXISTING_TESTS),
        ("read", ToolGroup.EXISTING_TESTS),
        ("conventions", ToolGroup.EXISTING_TESTS),
        ("write_spec", ToolGroup.FS),
        ("patch", ToolGroup.FS),
        ("diff", ToolGroup.FS),
        ("read", ToolGroup.FS),
        ("run", ToolGroup.PLAYWRIGHT_RUNNER),
        ("resolve", ToolGroup.SELECTORS),
        ("prefer_role", ToolGroup.SELECTORS),
        ("typecheck", ToolGroup.VALIDATION),
        ("lint", ToolGroup.VALIDATION),
        ("confirm", ToolGroup.HUMAN),
    ]:
        reg.register(ToolDef(name=name, group=group, handler=_noop))
    return reg


def test_tools_for_explorer():
    reg = _populated_registry()
    tools = tools_for_role(SubagentRole.EXPLORER, reg)
    qnames = {t.qualified_name for t in tools}
    assert "browser.navigate" in qnames
    assert "browser.snapshot" in qnames
    assert "cdp.console" in qnames
    assert "source.routes" in qnames
    assert "source.read" in qnames
    assert "existing_tests.list" in qnames
    assert "selectors.resolve" in qnames
    assert "fs.write_spec" not in qnames
    assert "playwright_runner.run" not in qnames
    assert "validation.typecheck" not in qnames


def test_tools_for_author():
    reg = _populated_registry()
    tools = tools_for_role(SubagentRole.AUTHOR, reg)
    qnames = {t.qualified_name for t in tools}
    assert "source.read" in qnames
    assert "source.grep" in qnames
    assert "source.routes" not in qnames
    assert "existing_tests.read" in qnames
    assert "existing_tests.conventions" in qnames
    assert "existing_tests.list" not in qnames
    assert "fs.write_spec" in qnames
    assert "fs.diff" in qnames
    assert "fs.read" in qnames
    assert "fs.patch" not in qnames
    assert "selectors.resolve" in qnames
    assert "selectors.prefer_role" in qnames
    assert "validation.typecheck" in qnames
    assert "validation.lint" in qnames
    assert "browser.navigate" not in qnames


def test_tools_for_debugger():
    reg = _populated_registry()
    tools = tools_for_role(SubagentRole.DEBUGGER, reg)
    qnames = {t.qualified_name for t in tools}
    assert "browser.snapshot" in qnames
    assert "browser.navigate" not in qnames
    assert "cdp.console" in qnames
    assert "fs.read" in qnames
    assert "fs.patch" in qnames
    assert "fs.write_spec" not in qnames
    assert "playwright_runner.run" in qnames
    assert "selectors.resolve" in qnames
    assert "selectors.prefer_role" not in qnames


def test_tools_for_coordinator():
    reg = _populated_registry()
    tools = tools_for_role(SubagentRole.COORDINATOR, reg)
    qnames = {t.qualified_name for t in tools}
    assert qnames == {"human.confirm"}


def test_tools_for_role_sorted():
    reg = _populated_registry()
    tools = tools_for_role(SubagentRole.EXPLORER, reg)
    qnames = [t.qualified_name for t in tools]
    assert qnames == sorted(qnames)


def test_tools_for_role_empty_registry():
    reg = ToolRegistry()
    tools = tools_for_role(SubagentRole.EXPLORER, reg)
    assert tools == []


def test_tools_for_role_excludes_inactive_groups():
    reg = ToolRegistry()
    reg.register(ToolDef(name="a11y_axe", group=ToolGroup.AUDIT, handler=_noop))
    reg.register(ToolDef(name="classify", group=ToolGroup.VISION, handler=_noop))
    tools = tools_for_role(SubagentRole.DEBUGGER, reg, active_groups=P1_ACTIVE_GROUPS)
    assert tools == []
