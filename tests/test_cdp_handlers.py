# tests/test_cdp_handlers.py
"""Tests for CDP tool handlers (screencast_start, screencast_stop, perf)."""

from __future__ import annotations

import dataclasses

import pytest

from e2e_agent.cdp.handlers import register_cdp_screencast_tools
from e2e_agent.enums import ErrorKind
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry, call_tool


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
