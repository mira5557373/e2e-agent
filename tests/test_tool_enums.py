"""Tests for ToolGroup and SubagentRole enums."""

from enum import StrEnum

from e2e_agent.enums import SubagentRole, ToolGroup


def test_tool_group_is_str_enum():
    assert issubclass(ToolGroup, StrEnum)


def test_tool_group_has_all_11_groups():
    expected = {
        "browser",
        "cdp",
        "source",
        "existing_tests",
        "fs",
        "playwright_runner",
        "selectors",
        "vision",
        "human",
        "validation",
        "audit",
    }
    assert {g.value for g in ToolGroup} == expected


def test_tool_group_string_value():
    assert ToolGroup.BROWSER == "browser"
    assert ToolGroup.PLAYWRIGHT_RUNNER == "playwright_runner"
    assert ToolGroup.EXISTING_TESTS == "existing_tests"


def test_subagent_role_is_str_enum():
    assert issubclass(SubagentRole, StrEnum)


def test_subagent_role_has_all_4_roles():
    expected = {"coordinator", "explorer", "author", "debugger"}
    assert {r.value for r in SubagentRole} == expected


def test_subagent_role_string_value():
    assert SubagentRole.COORDINATOR == "coordinator"
    assert SubagentRole.DEBUGGER == "debugger"
