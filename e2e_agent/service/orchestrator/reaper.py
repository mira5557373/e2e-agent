"""Sandbox reaper — detects crashed sandboxes via heartbeat absence (spec §9.7)."""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Awaitable, Callable

from redis.asyncio import Redis as AsyncRedis

from e2e_agent.events import EventBus, SandboxCrashed
from e2e_agent.service.orchestrator.pool import WarmPool
from e2e_agent.service.workers.heartbeat import HEARTBEAT_PREFIX

CrashCallback = Callable[[str, str], Awaitable[None]]


class SandboxReaper:
    """Background loop that detects crashed sandboxes via missing heartbeats."""

    def __init__(
        self,
        redis: AsyncRedis,
        pool: WarmPool,
        *,
        on_crash: CrashCallback | None = None,
        bus: EventBus | None = None,
        interval: float = 30,
        crash_threshold_s: int = 90,
    ) -> None:
        self._redis = redis
        self._pool = pool
        self._on_crash = on_crash
        self._bus = bus
        self._interval = interval
        self._crash_threshold_s = crash_threshold_s
        self._task: asyncio.Task[None] | None = None
        self._crashed: list[tuple[str, str]] = []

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
            await self.check_once()
            await asyncio.sleep(self._interval)

    async def check_once(self) -> list[str]:
        crashed: list[str] = []
        for sandbox_id, info in list(self._pool.active_sandboxes.items()):
            if info.job_id is None:
                continue
            if info.allocated_at and (time.time() - info.allocated_at) < self._crash_threshold_s:
                continue
            key = f"{HEARTBEAT_PREFIX}{info.job_id}"
            val = await self._redis.get(key)
            if val is None:
                crashed.append(sandbox_id)
                self._crashed.append((sandbox_id, info.job_id))
                if self._bus is not None:
                    self._bus.emit(
                        SandboxCrashed(
                            event_id="",
                            seq=0,
                            parent_event_id=None,
                            job_id="",
                            flow_id=None,
                            subagent="coordinator",
                            timestamp=0.0,
                            level="error",
                            sandbox_id=sandbox_id,
                            reason="heartbeat timeout",
                        )
                    )
                if self._on_crash is not None:
                    await self._on_crash(sandbox_id, info.job_id)
                await self._pool.release(sandbox_id)
        return crashed

    @property
    def crashed_sandboxes(self) -> list[tuple[str, str]]:
        return list(self._crashed)
