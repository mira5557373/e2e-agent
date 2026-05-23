"""Worker heartbeat liveness via Redis (spec §9.7)."""

from __future__ import annotations

import asyncio
import contextlib
import time

from redis.asyncio import Redis as AsyncRedis

HEARTBEAT_PREFIX = "heartbeat:"


class Heartbeat:
    def __init__(
        self,
        redis: AsyncRedis,
        job_id: str,
        interval: float = 30,
        ttl: int = 90,
    ) -> None:
        self._redis = redis
        self._job_id = job_id
        self._interval = interval
        self._ttl = ttl
        self._task: asyncio.Task[None] | None = None

    @property
    def key(self) -> str:
        return f"{HEARTBEAT_PREFIX}{self._job_id}"

    async def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _loop(self) -> None:
        while True:
            await self._redis.setex(self.key, self._ttl, str(time.time()))
            await asyncio.sleep(self._interval)
