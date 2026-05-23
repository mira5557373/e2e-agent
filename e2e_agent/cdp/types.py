"""CDP type definitions: CdpClient protocol, screencast configuration and result types."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

__all__ = [
    "CdpClient",
    "ScreencastConfig",
    "ScreencastStartResult",
    "ScreencastStopResult",
]


class CdpClient(Protocol):
    async def send(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]: ...

    def on(self, event: str, handler: Callable[..., Any]) -> None: ...

    def off(self, event: str, handler: Callable[..., Any]) -> None: ...


@dataclass
class ScreencastConfig:
    format: Literal["jpeg", "png"] = "jpeg"
    quality: int = 60
    max_width: int = 1280
    max_height: int = 720
    every_nth_frame: int = 1
    max_fps: float = 2.0
    max_inline_bytes: int = 32_768
    artifact_dir: str | None = None


@dataclass
class ScreencastStartResult:
    page_id: str
    config: ScreencastConfig


@dataclass
class ScreencastStopResult:
    page_id: str
    frames_captured: int
    frames_dropped: int
