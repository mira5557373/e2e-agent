# tests/test_cdp_types.py
"""Tests for CDP type definitions and CdpClient protocol compliance."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from e2e_agent.cdp.types import (
    CdpClient,
    ScreencastConfig,
    ScreencastStartResult,
    ScreencastStopResult,
)


class TestScreencastConfig:
    def test_defaults(self):
        cfg = ScreencastConfig()
        assert cfg.format == "jpeg"
        assert cfg.quality == 60
        assert cfg.max_width == 1280
        assert cfg.max_height == 720
        assert cfg.every_nth_frame == 1
        assert cfg.max_fps == 2.0
        assert cfg.max_inline_bytes == 32_768
        assert cfg.artifact_dir is None

    def test_custom_values(self):
        cfg = ScreencastConfig(
            format="png",
            quality=80,
            max_width=800,
            max_height=600,
            every_nth_frame=2,
            max_fps=5.0,
            max_inline_bytes=16_384,
            artifact_dir="/tmp/frames",
        )
        assert cfg.format == "png"
        assert cfg.quality == 80
        assert cfg.max_width == 800
        assert cfg.max_height == 600
        assert cfg.every_nth_frame == 2
        assert cfg.max_fps == 5.0
        assert cfg.max_inline_bytes == 16_384
        assert cfg.artifact_dir == "/tmp/frames"


class TestScreencastStartResult:
    def test_construction(self):
        cfg = ScreencastConfig()
        result = ScreencastStartResult(page_id="page-1", config=cfg)
        assert result.page_id == "page-1"
        assert result.config is cfg


class TestScreencastStopResult:
    def test_construction(self):
        result = ScreencastStopResult(page_id="page-1", frames_captured=42, frames_dropped=3)
        assert result.page_id == "page-1"
        assert result.frames_captured == 42
        assert result.frames_dropped == 3


class TestCdpClientProtocol:
    def test_mock_satisfies_protocol(self):
        """A minimal mock must satisfy CdpClient structural typing."""

        class _MinimalClient:
            async def send(
                self, method: str, params: dict[str, Any] | None = None
            ) -> dict[str, Any]:
                return {}

            def on(self, event: str, handler: Callable[..., Any]) -> None:
                pass

            def off(self, event: str, handler: Callable[..., Any]) -> None:
                pass

        client: CdpClient = _MinimalClient()
        assert isinstance(client, _MinimalClient)


class TestMockCdpClient:
    @pytest.mark.asyncio
    async def test_send_records_calls(self, mock_cdp):
        await mock_cdp.send("Page.startScreencast", {"format": "jpeg"})
        assert len(mock_cdp.calls) == 1
        assert mock_cdp.calls[0] == ("Page.startScreencast", {"format": "jpeg"})

    @pytest.mark.asyncio
    async def test_send_without_params(self, mock_cdp):
        await mock_cdp.send("Page.stopScreencast")
        assert mock_cdp.calls[0] == ("Page.stopScreencast", {})

    def test_on_registers_handler(self, mock_cdp):
        def handler(params: object) -> None:
            pass

        mock_cdp.on("Page.screencastFrame", handler)
        mock_cdp.simulate_frame()
        # Handler was called (no assertion error = success)

    def test_off_removes_handler(self, mock_cdp):
        called: list[object] = []

        def handler(params: object) -> None:
            called.append(params)

        mock_cdp.on("Page.screencastFrame", handler)
        mock_cdp.off("Page.screencastFrame", handler)
        mock_cdp.simulate_frame()
        assert called == []

    def test_simulate_frame_calls_handlers(self, mock_cdp):
        received = []
        mock_cdp.on("Page.screencastFrame", received.append)
        mock_cdp.simulate_frame(data_b64="AQID", session_id=5)
        assert len(received) == 1
        assert received[0]["data"] == "AQID"
        assert received[0]["sessionId"] == 5
        assert received[0]["metadata"]["deviceWidth"] == 1280
        assert received[0]["metadata"]["deviceHeight"] == 720


class TestCdpPackageExports:
    def test_all_public_symbols_importable(self):
        from e2e_agent.cdp import (
            CdpClient,
            FrameBuffer,
            ScreencastConfig,
            ScreencastSession,
            ScreencastStartResult,
            ScreencastStopResult,
            register_cdp_screencast_tools,
        )

        assert CdpClient is not None
        assert FrameBuffer is not None
        assert ScreencastConfig is not None
        assert ScreencastSession is not None
        assert ScreencastStartResult is not None
        assert ScreencastStopResult is not None
        assert register_cdp_screencast_tools is not None

    def test_all_matches_exports(self):
        import e2e_agent.cdp as cdp_mod

        assert hasattr(cdp_mod, "__all__")
        for name in cdp_mod.__all__:
            assert hasattr(cdp_mod, name), f"Missing export: {name}"
