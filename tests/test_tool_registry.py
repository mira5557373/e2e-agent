"""Tests for ToolDef, ToolRegistry, tool_def decorator, and call_tool."""

from e2e_agent.enums import ToolGroup
from e2e_agent.tools.registry import ToolDef


def _noop(ctx, **kwargs):
    return "ok"


def test_tool_def_construction():
    td = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    assert td.name == "navigate"
    assert td.group == ToolGroup.BROWSER
    assert td.handler is _noop
    assert td.version == 1
    assert td.timeout_s == 5.0
    assert td.description == ""
    assert td.read_only is False


def test_tool_def_qualified_name():
    td = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    assert td.qualified_name == "browser.navigate"


def test_tool_def_qualified_name_compound_group():
    td = ToolDef(name="run", group=ToolGroup.PLAYWRIGHT_RUNNER, handler=_noop)
    assert td.qualified_name == "playwright_runner.run"


def test_tool_def_custom_fields():
    td = ToolDef(
        name="snapshot",
        group=ToolGroup.BROWSER,
        handler=_noop,
        version=2,
        timeout_s=30.0,
        description="Condensed a11y tree + form schema",
        read_only=True,
    )
    assert td.version == 2
    assert td.timeout_s == 30.0
    assert td.description == "Condensed a11y tree + form schema"
    assert td.read_only is True
