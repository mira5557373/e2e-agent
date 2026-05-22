"""Tests for P1 tool stub registrations."""

import pytest

from e2e_agent.enums import ToolGroup
from e2e_agent.tools.registry import ToolRegistry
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
