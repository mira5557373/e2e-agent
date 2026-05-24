# e2e_agent/cdp/session.py
"""ScreencastSession: manages CDP screencast lifecycle (spec section 6.3)."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any

from e2e_agent.cdp.frames import FrameBuffer
from e2e_agent.cdp.types import (
    CdpClient,
    ScreencastConfig,
    ScreencastStartResult,
    ScreencastStopResult,
)
from e2e_agent.enums import ErrorKind
from e2e_agent.events import EventBus, ScreencastFrame
from e2e_agent.types import ToolResult

__all__ = ["ScreencastSession"]


class ScreencastSession:
    """Wraps a CdpClient to capture screencast frames and emit events."""

    def __init__(
        self,
        client: CdpClient,
        config: ScreencastConfig,
        bus: EventBus,
        page_id: str,
        flow_id: str | None = None,
    ) -> None:
        self._client = client
        self._config = config
        self._bus = bus
        self._page_id = page_id
        self._flow_id = flow_id
        artifact_dir = Path(config.artifact_dir) if config.artifact_dir else None
        file_ext = ".png" if config.format == "png" else ".jpg"
        self._buffer = FrameBuffer(
            max_fps=config.max_fps,
            max_inline_bytes=config.max_inline_bytes,
            artifact_dir=artifact_dir,
            file_ext=file_ext,
        )
        self._pending_acks: deque[int] = deque()
        self._active = False
        self._frame_handler: Any = None

    @property
    def active(self) -> bool:
        return self._active

    @property
    def frames_captured(self) -> int:
        return self._buffer.frames_accepted

    @property
    def frames_dropped(self) -> int:
        return self._buffer.frames_dropped

    def set_fps(self, fps: float) -> None:
        self._buffer.set_max_fps(fps)

    async def start(self) -> ToolResult[ScreencastStartResult]:
        if self._active:
            return ToolResult(
                ok=False,
                error="Screencast already active",
                error_kind=ErrorKind.INVALID,
            )
        self._frame_handler = self._on_frame
        self._client.on("Page.screencastFrame", self._frame_handler)
        await self._client.send(
            "Page.startScreencast",
            {
                "format": self._config.format,
                "quality": self._config.quality,
                "maxWidth": self._config.max_width,
                "maxHeight": self._config.max_height,
                "everyNthFrame": self._config.every_nth_frame,
            },
        )
        self._active = True
        return ToolResult(
            ok=True,
            value=ScreencastStartResult(
                page_id=self._page_id,
                config=self._config,
            ),
        )

    async def stop(self) -> ToolResult[ScreencastStopResult]:
        if not self._active:
            return ToolResult(
                ok=False,
                error="Screencast not active",
                error_kind=ErrorKind.INVALID,
            )
        await self._client.send("Page.stopScreencast")
        self._client.off("Page.screencastFrame", self._frame_handler)
        await self.flush_acks()
        self._active = False
        return ToolResult(
            ok=True,
            value=ScreencastStopResult(
                page_id=self._page_id,
                frames_captured=self._buffer.frames_accepted,
                frames_dropped=self._buffer.frames_dropped,
            ),
        )

    def _on_frame(self, params: dict[str, Any]) -> None:
        session_id = params.get("sessionId", 0)
        self._pending_acks.append(session_id)

        if not self._buffer.should_accept():
            self._buffer.drop()
            return

        data_b64 = params.get("data", "")
        metadata = params.get("metadata", {})
        jpeg_b64, artifact_url = self._buffer.accept(data_b64)

        self._bus.emit(
            ScreencastFrame(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=self._flow_id,
                subagent=None,
                timestamp=0.0,
                level="debug",
                page_id=self._page_id,
                jpeg_base64=jpeg_b64,
                artifact_url=artifact_url,
                width=metadata.get("deviceWidth", 0),
                height=metadata.get("deviceHeight", 0),
                timestamp_cdp=metadata.get("timestamp", 0.0),
            )
        )

    async def flush_acks(self) -> int:
        count = 0
        while self._pending_acks:
            sid = self._pending_acks.popleft()
            await self._client.send("Page.screencastFrameAck", {"sessionId": sid})
            count += 1
        return count
