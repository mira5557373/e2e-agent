# tests/test_cdp_session.py
"""Tests for ScreencastSession start/stop/frame handling."""

from __future__ import annotations

import pytest

from e2e_agent.cdp.session import ScreencastSession
from e2e_agent.cdp.types import ScreencastConfig
from e2e_agent.events import EventBus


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
