"""Redis-based job cancellation (spec §9.2, §9.7)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from redis.asyncio import Redis as AsyncRedis

CANCEL_KEY_PREFIX = "cancel:"
CANCEL_TTL = 14400


async def request_cancel(redis: AsyncRedis, job_id: str) -> None:
    await redis.set(f"{CANCEL_KEY_PREFIX}{job_id}", "1", ex=CANCEL_TTL)


async def is_cancelled(redis: AsyncRedis, job_id: str) -> bool:
    return await redis.exists(f"{CANCEL_KEY_PREFIX}{job_id}") > 0


async def clear_cancel(redis: AsyncRedis, job_id: str) -> None:
    await redis.delete(f"{CANCEL_KEY_PREFIX}{job_id}")


async def watch_cancel(
    redis: AsyncRedis,
    job_id: str,
    on_cancel: Callable[[], None],
    interval: float = 5.0,
) -> None:
    while True:
        if await is_cancelled(redis, job_id):
            on_cancel()
            return
        await asyncio.sleep(interval)
