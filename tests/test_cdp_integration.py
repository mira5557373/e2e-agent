# tests/test_cdp_integration.py
"""Integration tests for the CDP screencast lifecycle."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

from e2e_agent.cdp.handlers import register_cdp_screencast_tools
from e2e_agent.enums import ToolGroup
from e2e_agent.events import Event, EventBus, ScreencastFrame
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry, call_tool
from e2e_agent.tools.stubs import register_p1_tools


class TestScreencastLifecycle:
    @pytest.mark.asyncio
    async def test_start_capture_frames_stop(
        self, tmp_project, path_policy, network_policy, redactor, mock_cdp
    ):
        """Full lifecycle: start -> receive frames -> stop -> verify events + acks."""
        bus = EventBus(job_id="lifecycle-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        registry = ToolRegistry()
        register_cdp_screencast_tools(registry)

        ctx = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=mock_cdp,
        )

        # Start
        start_tool = registry.get("cdp.screencast_start")
        r_start = await call_tool(start_tool, ctx, page_id="page-1", quality=50, max_fps=0.0)
        assert r_start.ok is True

        # Simulate 3 frames
        for i in range(3):
            mock_cdp.simulate_frame(
                data_b64=f"frame-{i}",
                session_id=i + 1,
                device_width=800,
                device_height=600,
            )

        # Stop
        stop_tool = registry.get("cdp.screencast_stop")
        r_stop = await call_tool(stop_tool, ctx, page_id="page-1")
        assert r_stop.ok is True
        assert r_stop.value.frames_captured == 3
        assert r_stop.value.frames_dropped == 0

        # Verify events
        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 3
        assert all(f.page_id == "page-1" for f in frames)
        assert all(f.width == 800 for f in frames)
        assert all(f.height == 600 for f in frames)
        assert all(f.seq > 0 for f in frames)

        # Verify acks sent
        ack_calls = [c for c in mock_cdp.calls if c[0] == "Page.screencastFrameAck"]
        assert len(ack_calls) == 3
        assert [c[1]["sessionId"] for c in ack_calls] == [1, 2, 3]

    @pytest.mark.asyncio
    async def test_large_frame_artifact_overflow(
        self, tmp_project, path_policy, network_policy, redactor, mock_cdp
    ):
        """Frames exceeding 32KB are saved to disk artifacts."""
        bus = EventBus(job_id="artifact-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        registry = ToolRegistry()
        register_cdp_screencast_tools(registry)

        ctx = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=mock_cdp,
        )

        start_tool = registry.get("cdp.screencast_start")
        await call_tool(start_tool, ctx, page_id="page-1", max_fps=0.0)

        # Create a large frame (> 32KB in base64)
        raw_jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 40_000
        large_b64 = base64.b64encode(raw_jpeg).decode()
        mock_cdp.simulate_frame(data_b64=large_b64, session_id=1)

        # Also send a small frame
        mock_cdp.simulate_frame(data_b64="small", session_id=2)

        stop_tool = registry.get("cdp.screencast_stop")
        await call_tool(stop_tool, ctx, page_id="page-1")

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 2

        # Large frame -> artifact
        large_frame = frames[0]
        assert large_frame.jpeg_base64 is None
        assert large_frame.artifact_url is not None
        saved = Path(large_frame.artifact_url)
        assert saved.exists()
        assert saved.read_bytes() == raw_jpeg

        # Small frame -> inline
        small_frame = frames[1]
        assert small_frame.jpeg_base64 == "small"
        assert small_frame.artifact_url is None

    @pytest.mark.asyncio
    async def test_throttled_frames_dropped(
        self, tmp_project, path_policy, network_policy, redactor, mock_cdp
    ):
        """With max_fps=1, rapid frames should be throttled."""
        bus = EventBus(job_id="throttle-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        registry = ToolRegistry()
        register_cdp_screencast_tools(registry)

        ctx = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=mock_cdp,
        )

        start_tool = registry.get("cdp.screencast_start")
        await call_tool(start_tool, ctx, page_id="page-1", max_fps=1.0)

        # Rapid-fire 5 frames — only the first should be accepted
        for i in range(5):
            mock_cdp.simulate_frame(data_b64=f"f{i}", session_id=i + 1)

        stop_tool = registry.get("cdp.screencast_stop")
        r = await call_tool(stop_tool, ctx, page_id="page-1")

        assert r.value.frames_captured == 1
        assert r.value.frames_dropped == 4

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 1
        assert frames[0].jpeg_base64 == "f0"

    @pytest.mark.asyncio
    async def test_full_registry_with_p1_stubs_and_p2_screencast(self):
        """Verify P1 stubs + P2 CDP tools coexist in a full registry."""
        registry = ToolRegistry()
        register_p1_tools(registry)
        register_cdp_screencast_tools(registry)

        cdp_tools = registry.list_group(ToolGroup.CDP)
        assert {t.name for t in cdp_tools} == {
            "console",
            "network",
            "exceptions",
            "screencast_start",
            "screencast_stop",
            "perf",
        }

        # P1 tools still registered
        assert registry.get("browser.navigate") is not None
        assert registry.get("source.routes") is not None
        assert registry.get("playwright_runner.run") is not None

    @pytest.mark.asyncio
    async def test_multiple_pages_independent(
        self, tmp_project, path_policy, network_policy, redactor, mock_cdp
    ):
        """Two different page_ids can have independent screencast sessions."""
        bus = EventBus(job_id="multi-page", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        cdp1 = mock_cdp  # first page uses the fixture instance
        cdp2 = type(mock_cdp)()  # second page gets a fresh instance

        registry = ToolRegistry()
        register_cdp_screencast_tools(registry)

        ctx1 = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=cdp1,
        )
        ctx2 = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=cdp2,
        )

        start = registry.get("cdp.screencast_start")
        stop = registry.get("cdp.screencast_stop")

        await call_tool(start, ctx1, page_id="page-A", max_fps=0.0)
        await call_tool(start, ctx2, page_id="page-B", max_fps=0.0)

        cdp1.simulate_frame(data_b64="A-frame")
        cdp2.simulate_frame(data_b64="B-frame")
        cdp2.simulate_frame(data_b64="B-frame-2")

        r_a = await call_tool(stop, ctx1, page_id="page-A")
        r_b = await call_tool(stop, ctx2, page_id="page-B")

        assert r_a.value.frames_captured == 1
        assert r_b.value.frames_captured == 2

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        page_a = [f for f in frames if f.page_id == "page-A"]
        page_b = [f for f in frames if f.page_id == "page-B"]
        assert len(page_a) == 1
        assert len(page_b) == 2
