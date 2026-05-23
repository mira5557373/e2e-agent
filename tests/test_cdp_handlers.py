# tests/test_cdp_handlers.py
"""Tests for CDP tool handlers (screencast_start, screencast_stop, perf)."""

from __future__ import annotations

import dataclasses

from e2e_agent.tools.context import ToolContext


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
