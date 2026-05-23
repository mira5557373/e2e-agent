"""FlowQueue: priority-ordered, bounded async queue for flow dispatch (spec section 4.2)."""

from __future__ import annotations

import asyncio
import itertools
from typing import Final

from e2e_agent.types import FlowSpec

_PRIORITY_MAP: Final[dict[str, int]] = {"p0": 0, "p1": 1, "p2": 2}
_SENTINEL_RANK: Final[int] = 99

__all__ = ["FlowQueue"]


class FlowQueue:
    """Bounded async priority queue for FlowSpec dispatch.

    Priority ordering: p0 < p1 < p2 (lower rank = higher priority).
    Within same priority, FIFO by discovery order.
    Sentinel termination: close() enqueues a marker; get() returns None.
    """

    def __init__(self, maxsize: int = 0) -> None:
        self._queue: asyncio.PriorityQueue[tuple[int, int, FlowSpec | None]] = (
            asyncio.PriorityQueue(maxsize=maxsize)
        )
        self._counter = itertools.count()

    async def put(self, flow: FlowSpec) -> None:
        """Enqueue a flow. Blocks if queue is bounded and full."""
        rank = _PRIORITY_MAP.get(flow.priority, 2)
        seq = next(self._counter)
        await self._queue.put((rank, seq, flow))

    async def get(self) -> FlowSpec | None:
        """Dequeue the highest-priority flow, or None if sentinel received."""
        _, _, flow = await self._queue.get()
        return flow

    async def close(self) -> None:
        """Signal no more flows will be added."""
        await self._queue.put((_SENTINEL_RANK, 0, None))

    def qsize(self) -> int:
        """Current number of items (including sentinel if enqueued)."""
        return self._queue.qsize()
