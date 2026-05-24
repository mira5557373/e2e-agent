# e2e_agent/cdp/frames.py
"""FrameBuffer: fps throttle, 32KB inline check, artifact overflow to disk."""

from __future__ import annotations

import base64
import time
from pathlib import Path

from ulid import ULID

__all__ = ["FrameBuffer"]


class FrameBuffer:
    def __init__(
        self,
        max_fps: float = 2.0,
        max_inline_bytes: int = 32_768,
        artifact_dir: Path | None = None,
        file_ext: str = ".jpg",
    ) -> None:
        self._min_interval = 1.0 / max_fps if max_fps > 0 else 0.0
        self._last_accepted: float = float("-inf")
        self._max_inline = max_inline_bytes
        self._artifact_dir = artifact_dir
        self._file_ext = file_ext
        self._accepted = 0
        self._dropped = 0

    def should_accept(self, now: float | None = None) -> bool:
        t = now if now is not None else time.monotonic()
        return (t - self._last_accepted) >= self._min_interval

    def accept(self, data_b64: str, now: float | None = None) -> tuple[str | None, str | None]:
        """Process an accepted frame. Returns (jpeg_base64, artifact_url)."""
        t = now if now is not None else time.monotonic()
        self._last_accepted = t
        self._accepted += 1

        if len(data_b64) <= self._max_inline:
            return data_b64, None

        if self._artifact_dir is None:
            return data_b64, None

        raw = base64.b64decode(data_b64)
        self._artifact_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{ULID()}{self._file_ext}"
        path = self._artifact_dir / filename
        path.write_bytes(raw)
        return None, str(path)

    def drop(self) -> None:
        self._dropped += 1

    def set_max_fps(self, fps: float) -> None:
        self._min_interval = 1.0 / fps if fps > 0 else 0.0

    @property
    def frames_accepted(self) -> int:
        return self._accepted

    @property
    def frames_dropped(self) -> int:
        return self._dropped
