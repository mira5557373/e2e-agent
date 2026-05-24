"""Screencast control watcher: polls Redis for FPS/viewport commands."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from redis.asyncio import Redis as AsyncRedis

from e2e_agent.service.routers.screencast import SCREENCAST_CTRL_PREFIX

logger = logging.getLogger(__name__)

FPS_LEVEL_MAP: dict[str, float] = {
    "high": 10.0,
    "medium": 5.0,
    "low": 2.0,
    "action-only": 0.0,
}


class ScreencastControlWatcher:
    """Watches a Redis key for screencast config changes and applies them."""

    def __init__(
        self,
        redis: AsyncRedis,
        job_id: str,
        sessions: dict[str, Any],
        poll_interval: float = 1.0,
    ) -> None:
        self._redis = redis
        self._job_id = job_id
        self._sessions = sessions
        self._poll_interval = poll_interval
        self._running = False

    async def check_once(self) -> None:
        """Read current config from Redis and apply to all active sessions."""
        key = f"{SCREENCAST_CTRL_PREFIX}{self._job_id}"
        raw = await self._redis.get(key)
        if raw is None:
            return

        try:
            config = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return

        fps_level = config.get("fps_level", "high")
        fps = FPS_LEVEL_MAP.get(fps_level, 10.0)

        for session in self._sessions.values():
            session.set_fps(fps)

    async def run(self) -> None:
        """Poll loop — call cancel via stop()."""
        self._running = True
        while self._running:
            try:
                await self.check_once()
            except Exception:
                logger.exception("Screencast control check failed")
            await asyncio.sleep(self._poll_interval)

    def stop(self) -> None:
        self._running = False
