"""Tests for ToolDef, ToolRegistry, tool_def decorator, and call_tool."""

import pytest

from e2e_agent.enums import ToolGroup
from e2e_agent.tools.registry import ToolDef, ToolRegistry, tool_def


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


# --- ToolRegistry tests ---


def test_registry_register_and_get():
    reg = ToolRegistry()
    td = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    reg.register(td)
    assert reg.get("browser.navigate") is td


def test_registry_get_raises_on_unknown():
    reg = ToolRegistry()
    with pytest.raises(KeyError, match="browser.navigate"):
        reg.get("browser.navigate")


def test_registry_duplicate_raises():
    reg = ToolRegistry()
    td = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    reg.register(td)
    with pytest.raises(ValueError, match="already registered"):
        reg.register(td)


def test_registry_list_group():
    reg = ToolRegistry()
    t1 = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    t2 = ToolDef(name="click", group=ToolGroup.BROWSER, handler=_noop)
    t3 = ToolDef(name="console", group=ToolGroup.CDP, handler=_noop)
    reg.register(t1)
    reg.register(t2)
    reg.register(t3)
    browser_tools = reg.list_group(ToolGroup.BROWSER)
    assert len(browser_tools) == 2
    assert {t.name for t in browser_tools} == {"navigate", "click"}


def test_registry_list_group_empty():
    reg = ToolRegistry()
    assert reg.list_group(ToolGroup.VISION) == []


def test_registry_list_all():
    reg = ToolRegistry()
    t1 = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    t2 = ToolDef(name="console", group=ToolGroup.CDP, handler=_noop)
    reg.register(t1)
    reg.register(t2)
    assert len(reg.list_all()) == 2


def test_registry_same_name_different_groups():
    reg = ToolRegistry()
    t1 = ToolDef(name="read", group=ToolGroup.SOURCE, handler=_noop)
    t2 = ToolDef(name="read", group=ToolGroup.FS, handler=_noop)
    reg.register(t1)
    reg.register(t2)
    assert reg.get("source.read") is t1
    assert reg.get("fs.read") is t2
    assert len(reg.list_all()) == 2


# --- tool_def decorator tests ---


def test_tool_def_decorator_attaches_metadata():
    @tool_def(name="navigate", group=ToolGroup.BROWSER, timeout_s=30.0)
    def navigate(ctx, url: str):
        return url

    assert hasattr(navigate, "_tool_def")
    td = navigate._tool_def
    assert td.name == "navigate"
    assert td.group == ToolGroup.BROWSER
    assert td.timeout_s == 30.0
    assert td.handler is navigate


def test_tool_def_decorator_preserves_callable():
    @tool_def(name="read", group=ToolGroup.FS, read_only=True)
    def read_file(ctx, path: str):
        return f"contents of {path}"

    assert read_file(None, path="/tmp/x") == "contents of /tmp/x"


def test_tool_def_decorator_all_params():
    @tool_def(
        name="snapshot",
        group=ToolGroup.BROWSER,
        version=2,
        timeout_s=30.0,
        description="Condensed a11y tree",
        read_only=True,
    )
    def snapshot(ctx):
        return {}

    td = snapshot._tool_def
    assert td.version == 2
    assert td.description == "Condensed a11y tree"
    assert td.read_only is True
