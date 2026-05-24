# tests/test_cdp_handlers.py
"""Tests for CDP tool handlers (screencast_start, screencast_stop, perf)."""

from __future__ import annotations

import dataclasses

import pytest

from e2e_agent.cdp.handlers import register_cdp_screencast_tools
from e2e_agent.enums import ErrorKind, SubagentRole, ToolGroup
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.permissions import P2_ACTIVE_GROUPS, tools_for_role
from e2e_agent.tools.registry import ToolRegistry, call_tool
from e2e_agent.tools.stubs import register_p1_tools


class TestToolContextCdpClient:
    def test_tool_context_has_cdp_client_field(self):
        fields = {f.name for f in dataclasses.fields(ToolContext)}
        assert "cdp_client" in fields

    def test_cdp_client_defaults_to_none(self, tmp_project, path_policy, network_policy, bus):
        ctx = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
        )
        assert ctx.cdp_client is None

    def test_cdp_client_set_to_mock(self, tmp_project, path_policy, network_policy, bus, mock_cdp):
        ctx = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=mock_cdp,
        )
        assert ctx.cdp_client is mock_cdp


@pytest.fixture
def cdp_registry() -> ToolRegistry:
    registry = ToolRegistry()
    register_cdp_screencast_tools(registry)
    return registry


@pytest.fixture
def cdp_context(tmp_project, path_policy, network_policy, bus, mock_cdp) -> ToolContext:
    return ToolContext(
        project_root=tmp_project,
        path_policy=path_policy,
        network_policy=network_policy,
        bus=bus,
        cdp_client=mock_cdp,
        correlation_id="cdp-test-001",
    )


class TestScreencastStartHandler:
    @pytest.mark.asyncio
    async def test_start_returns_ok(self, cdp_registry, cdp_context, mock_cdp):
        tool = cdp_registry.get("cdp.screencast_start")
        result = await call_tool(tool, cdp_context, page_id="page-1")

        assert result.ok is True
        assert result.value.page_id == "page-1"
        cdp_calls = [c for c in mock_cdp.calls if c[0] == "Page.startScreencast"]
        assert len(cdp_calls) == 1

    @pytest.mark.asyncio
    async def test_start_custom_quality_and_fps(self, cdp_registry, cdp_context, mock_cdp):
        tool = cdp_registry.get("cdp.screencast_start")
        result = await call_tool(tool, cdp_context, page_id="page-1", quality=80, max_fps=5.0)

        assert result.ok is True
        assert result.value.config.quality == 80
        assert result.value.config.max_fps == 5.0

    @pytest.mark.asyncio
    async def test_start_without_cdp_client_fails(self, cdp_registry, cdp_context):
        cdp_context.cdp_client = None
        tool = cdp_registry.get("cdp.screencast_start")
        result = await call_tool(tool, cdp_context, page_id="page-1")

        assert result.ok is False
        assert result.error_kind == ErrorKind.INVALID
        assert "No CDP client" in result.error

    @pytest.mark.asyncio
    async def test_start_duplicate_page_id_fails(self, cdp_registry, cdp_context):
        tool = cdp_registry.get("cdp.screencast_start")
        r1 = await call_tool(tool, cdp_context, page_id="page-1")
        assert r1.ok is True
        r2 = await call_tool(tool, cdp_context, page_id="page-1")
        assert r2.ok is False
        assert "already active" in r2.error


class TestScreencastStopHandler:
    @pytest.mark.asyncio
    async def test_stop_returns_ok(self, cdp_registry, cdp_context, mock_cdp):
        start_tool = cdp_registry.get("cdp.screencast_start")
        await call_tool(start_tool, cdp_context, page_id="page-1")

        mock_cdp.simulate_frame(data_b64="AA", session_id=1)
        mock_cdp.simulate_frame(data_b64="BB", session_id=2)

        stop_tool = cdp_registry.get("cdp.screencast_stop")
        result = await call_tool(stop_tool, cdp_context, page_id="page-1")

        assert result.ok is True
        assert result.value.page_id == "page-1"
        # Second frame is dropped by FPS throttle (both arrive in same instant)
        assert result.value.frames_captured == 1
        assert result.value.frames_dropped == 1

    @pytest.mark.asyncio
    async def test_stop_without_start_fails(self, cdp_registry, cdp_context):
        tool = cdp_registry.get("cdp.screencast_stop")
        result = await call_tool(tool, cdp_context, page_id="page-1")

        assert result.ok is False
        assert result.error_kind == ErrorKind.INVALID
        assert "No active screencast" in result.error

    @pytest.mark.asyncio
    async def test_stop_flushes_acks(self, cdp_registry, cdp_context, mock_cdp):
        start_tool = cdp_registry.get("cdp.screencast_start")
        await call_tool(start_tool, cdp_context, page_id="page-1")
        mock_cdp.simulate_frame(session_id=10)

        stop_tool = cdp_registry.get("cdp.screencast_stop")
        await call_tool(stop_tool, cdp_context, page_id="page-1")

        ack_calls = [c for c in mock_cdp.calls if c[0] == "Page.screencastFrameAck"]
        assert len(ack_calls) == 1
        assert ack_calls[0][1] == {"sessionId": 10}

    @pytest.mark.asyncio
    async def test_stop_allows_restart(self, cdp_registry, cdp_context):
        start_tool = cdp_registry.get("cdp.screencast_start")
        stop_tool = cdp_registry.get("cdp.screencast_stop")

        r1 = await call_tool(start_tool, cdp_context, page_id="page-1")
        assert r1.ok is True
        r2 = await call_tool(stop_tool, cdp_context, page_id="page-1")
        assert r2.ok is True
        r3 = await call_tool(start_tool, cdp_context, page_id="page-1")
        assert r3.ok is True


class TestCdpPerfStub:
    @pytest.mark.asyncio
    async def test_perf_returns_not_implemented(self, cdp_registry, cdp_context):
        tool = cdp_registry.get("cdp.perf")
        result = await call_tool(tool, cdp_context)

        assert result.ok is False
        assert "not yet implemented" in result.error


class TestScreencastSessionRegistry:
    def test_register_returns_sessions_dict(self):
        """register_cdp_screencast_tools returns the sessions dict."""
        registry = ToolRegistry()
        sessions = register_cdp_screencast_tools(registry)
        assert isinstance(sessions, dict)
        assert len(sessions) == 0


class TestCdpToolRegistration:
    def test_all_three_tools_registered(self, cdp_registry):
        tools = cdp_registry.list_group(ToolGroup.CDP)
        names = {t.name for t in tools}
        assert names == {"screencast_start", "screencast_stop", "perf"}

    def test_all_tools_are_cdp_group(self, cdp_registry):
        for tool in cdp_registry.list_group(ToolGroup.CDP):
            assert tool.group == ToolGroup.CDP

    def test_screencast_tools_have_30s_timeout(self, cdp_registry):
        for name in ("screencast_start", "screencast_stop", "perf"):
            tool = cdp_registry.get(f"cdp.{name}")
            assert tool.timeout_s == 30.0

    def test_stop_and_perf_are_read_only(self, cdp_registry):
        assert cdp_registry.get("cdp.screencast_stop").read_only is True
        assert cdp_registry.get("cdp.perf").read_only is True

    def test_start_is_not_read_only(self, cdp_registry):
        assert cdp_registry.get("cdp.screencast_start").read_only is False


class TestCdpToolPermissions:
    @pytest.fixture
    def full_registry(self) -> ToolRegistry:
        registry = ToolRegistry()
        register_p1_tools(registry)
        register_cdp_screencast_tools(registry)
        return registry

    def test_explorer_can_access_all_cdp_tools(self, full_registry):
        explorer_tools = tools_for_role(
            SubagentRole.EXPLORER, full_registry, active_groups=P2_ACTIVE_GROUPS
        )
        cdp_tools = [t for t in explorer_tools if t.group == ToolGroup.CDP]
        names = {t.name for t in cdp_tools}
        assert "screencast_start" in names
        assert "screencast_stop" in names
        assert "perf" in names

    def test_debugger_can_access_all_cdp_tools(self, full_registry):
        debugger_tools = tools_for_role(
            SubagentRole.DEBUGGER, full_registry, active_groups=P2_ACTIVE_GROUPS
        )
        cdp_tools = [t for t in debugger_tools if t.group == ToolGroup.CDP]
        names = {t.name for t in cdp_tools}
        assert "screencast_start" in names
        assert "screencast_stop" in names
        assert "perf" in names

    def test_author_cannot_access_cdp_tools(self, full_registry):
        author_tools = tools_for_role(
            SubagentRole.AUTHOR, full_registry, active_groups=P2_ACTIVE_GROUPS
        )
        cdp_tools = [t for t in author_tools if t.group == ToolGroup.CDP]
        assert cdp_tools == []

    def test_coordinator_cannot_access_cdp_tools(self, full_registry):
        coord_tools = tools_for_role(
            SubagentRole.COORDINATOR,
            full_registry,
            active_groups=P2_ACTIVE_GROUPS,
        )
        cdp_tools = [t for t in coord_tools if t.group == ToolGroup.CDP]
        assert cdp_tools == []

    def test_p1_and_p2_cdp_tools_coexist(self, full_registry):
        """P1 CDP stubs (console, network, exceptions) coexist with P2 screencast tools."""
        cdp_tools = full_registry.list_group(ToolGroup.CDP)
        names = {t.name for t in cdp_tools}
        assert names == {
            "console",
            "network",
            "exceptions",
            "screencast_start",
            "screencast_stop",
            "perf",
        }
