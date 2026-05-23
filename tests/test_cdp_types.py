# tests/test_cdp_types.py
"""Tests for CDP type definitions and CdpClient protocol compliance."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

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
