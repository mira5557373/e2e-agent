# tests/test_cdp_session.py
"""Tests for ScreencastSession start/stop/frame handling."""

from __future__ import annotations

import pytest

from e2e_agent.cdp.session import ScreencastSession
from e2e_agent.cdp.types import ScreencastConfig
from e2e_agent.enums import ErrorKind
from e2e_agent.events import Event, EventBus, ScreencastFrame


class TestScreencastSessionStart:
    @pytest.mark.asyncio
    async def test_start_sends_cdp_command(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(quality=50, max_width=800, max_height=600),
            bus=bus,
            page_id="page-1",
        )

        result = await session.start()

        assert result.ok is True
        assert result.value.page_id == "page-1"
        assert result.value.config.quality == 50
        cdp_calls = [c for c in mock_cdp.calls if c[0] == "Page.startScreencast"]
        assert len(cdp_calls) == 1
        params = cdp_calls[0][1]
        assert params["format"] == "jpeg"
        assert params["quality"] == 50
        assert params["maxWidth"] == 800
        assert params["maxHeight"] == 600
        assert params["everyNthFrame"] == 1

    @pytest.mark.asyncio
    async def test_start_registers_frame_handler(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )

        await session.start()
        assert "Page.screencastFrame" in mock_cdp._handlers
        assert len(mock_cdp._handlers["Page.screencastFrame"]) == 1

    @pytest.mark.asyncio
    async def test_start_sets_active(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        assert session.active is False
        await session.start()
        assert session.active is True


class TestScreencastSessionFrameHandling:
    @pytest.mark.asyncio
    async def test_frame_emits_screencast_event(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
            flow_id="flow-1",
        )
        await session.start()
        mock_cdp.simulate_frame(data_b64="AQID", session_id=1)

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 1
        assert frames[0].page_id == "page-1"
        assert frames[0].flow_id == "flow-1"
        assert frames[0].jpeg_base64 == "AQID"
        assert frames[0].artifact_url is None
        assert frames[0].width == 1280
        assert frames[0].height == 720
        assert frames[0].level == "debug"

    @pytest.mark.asyncio
    async def test_frame_queues_ack(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        mock_cdp.simulate_frame(session_id=7)

        assert len(session._pending_acks) == 1
        assert session._pending_acks[0] == 7

    @pytest.mark.asyncio
    async def test_throttled_frame_dropped_but_still_queues_ack(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=1.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()

        # First frame accepted (buffer._last_accepted starts at -inf)
        mock_cdp.simulate_frame(data_b64="AA", session_id=1)
        # Second frame immediately — should be throttled
        mock_cdp.simulate_frame(data_b64="BB", session_id=2)

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 1
        assert session.frames_captured == 1
        assert session.frames_dropped == 1
        # Both frames queued an ack
        assert len(session._pending_acks) == 2

    @pytest.mark.asyncio
    async def test_frame_metadata_extracted(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        mock_cdp.simulate_frame(device_width=800, device_height=600, timestamp=12345.678)

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert frames[0].width == 800
        assert frames[0].height == 600
        assert frames[0].timestamp_cdp == 12345.678

    @pytest.mark.asyncio
    async def test_multiple_frames_accepted_at_rate(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()

        for i in range(5):
            mock_cdp.simulate_frame(data_b64=f"frame-{i}", session_id=i)

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 5
        assert session.frames_captured == 5
        assert session.frames_dropped == 0


class TestScreencastSessionStop:
    @pytest.mark.asyncio
    async def test_stop_sends_cdp_command(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        mock_cdp.simulate_frame(session_id=1)
        mock_cdp.simulate_frame(session_id=2)

        result = await session.stop()

        assert result.ok is True
        assert result.value.page_id == "page-1"
        assert result.value.frames_captured == 2
        assert result.value.frames_dropped == 0
        stop_calls = [c for c in mock_cdp.calls if c[0] == "Page.stopScreencast"]
        assert len(stop_calls) == 1

    @pytest.mark.asyncio
    async def test_stop_flushes_pending_acks(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        mock_cdp.simulate_frame(session_id=10)
        mock_cdp.simulate_frame(session_id=20)

        await session.stop()

        ack_calls = [c for c in mock_cdp.calls if c[0] == "Page.screencastFrameAck"]
        assert len(ack_calls) == 2
        assert ack_calls[0][1] == {"sessionId": 10}
        assert ack_calls[1][1] == {"sessionId": 20}

    @pytest.mark.asyncio
    async def test_stop_unregisters_frame_handler(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        await session.stop()

        handlers = mock_cdp._handlers.get("Page.screencastFrame", [])
        assert len(handlers) == 0

    @pytest.mark.asyncio
    async def test_stop_sets_inactive(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        assert session.active is True
        await session.stop()
        assert session.active is False


class TestScreencastSessionFlushAcks:
    @pytest.mark.asyncio
    async def test_flush_sends_all_pending(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        mock_cdp.simulate_frame(session_id=1)
        mock_cdp.simulate_frame(session_id=2)
        mock_cdp.simulate_frame(session_id=3)

        count = await session.flush_acks()

        assert count == 3
        assert len(session._pending_acks) == 0

    @pytest.mark.asyncio
    async def test_flush_empty_returns_zero(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        count = await session.flush_acks()
        assert count == 0


class TestScreencastSessionErrors:
    @pytest.mark.asyncio
    async def test_start_when_already_active(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        result = await session.start()

        assert result.ok is False
        assert result.error_kind == ErrorKind.INVALID
        assert "already active" in result.error

    @pytest.mark.asyncio
    async def test_stop_when_not_active(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        result = await session.stop()

        assert result.ok is False
        assert result.error_kind == ErrorKind.INVALID
        assert "not active" in result.error

    @pytest.mark.asyncio
    async def test_start_stop_start_cycle(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        r1 = await session.start()
        assert r1.ok is True
        r2 = await session.stop()
        assert r2.ok is True
        r3 = await session.start()
        assert r3.ok is True
        assert session.active is True
        # Verify handler was re-registered after restart
        handlers = mock_cdp._handlers.get("Page.screencastFrame", [])
        assert len(handlers) == 1


class TestScreencastSessionDynamicFps:
    @pytest.mark.asyncio
    async def test_set_fps_delegates_to_frame_buffer(self, mock_cdp, redactor):
        """set_fps updates the underlying FrameBuffer's max FPS."""
        bus = EventBus(job_id="sc-test", redactor=redactor)
        config = ScreencastConfig(max_fps=2.0)
        session = ScreencastSession(client=mock_cdp, config=config, bus=bus, page_id="p1")
        await session.start()

        session.set_fps(10.0)

        # The FrameBuffer's min interval should now be 0.1s (10 FPS)
        assert session._buffer._min_interval == pytest.approx(0.1)

    @pytest.mark.asyncio
    async def test_set_fps_on_inactive_session_still_works(self, mock_cdp, redactor):
        """set_fps can be called even before start — pre-configures the buffer."""
        bus = EventBus(job_id="sc-test", redactor=redactor)
        config = ScreencastConfig(max_fps=2.0)
        session = ScreencastSession(client=mock_cdp, config=config, bus=bus, page_id="p1")
        session.set_fps(5.0)
        assert session._buffer._min_interval == pytest.approx(0.2)
