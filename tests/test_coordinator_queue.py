"""Tests for FlowQueue priority ordering, sentinel termination, and qsize."""

import asyncio
import contextlib

import pytest

from e2e_agent.coordinator.queue import FlowQueue
from e2e_agent.types import FlowSpec


def _make_flow(flow_id: str, priority: str = "p1") -> FlowSpec:
    return FlowSpec(
        id=flow_id,
        title=f"Test {flow_id}",
        start_url=f"http://localhost/{flow_id}",
        role=None,
        priority=priority,
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=[],
        related_routes=[],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )


class TestFlowQueuePriority:
    @pytest.mark.asyncio
    async def test_p0_before_p1_before_p2(self):
        q = FlowQueue()
        await q.put(_make_flow("f-p2", "p2"))
        await q.put(_make_flow("f-p0", "p0"))
        await q.put(_make_flow("f-p1", "p1"))
        await q.close()

        got = []
        while (flow := await q.get()) is not None:
            got.append(flow.id)
        assert got == ["f-p0", "f-p1", "f-p2"]

    @pytest.mark.asyncio
    async def test_fifo_within_same_priority(self):
        q = FlowQueue()
        await q.put(_make_flow("f-a", "p1"))
        await q.put(_make_flow("f-b", "p1"))
        await q.put(_make_flow("f-c", "p1"))
        await q.close()

        got = []
        while (flow := await q.get()) is not None:
            got.append(flow.id)
        assert got == ["f-a", "f-b", "f-c"]

    @pytest.mark.asyncio
    async def test_mixed_priorities(self):
        q = FlowQueue()
        await q.put(_make_flow("p1-a", "p1"))
        await q.put(_make_flow("p0-a", "p0"))
        await q.put(_make_flow("p2-a", "p2"))
        await q.put(_make_flow("p0-b", "p0"))
        await q.put(_make_flow("p1-b", "p1"))
        await q.close()

        got = []
        while (flow := await q.get()) is not None:
            got.append(flow.id)
        assert got == ["p0-a", "p0-b", "p1-a", "p1-b", "p2-a"]


class TestFlowQueueSentinel:
    @pytest.mark.asyncio
    async def test_close_returns_none(self):
        q = FlowQueue()
        await q.close()
        assert await q.get() is None

    @pytest.mark.asyncio
    async def test_sentinel_is_last(self):
        q = FlowQueue()
        await q.put(_make_flow("f-1", "p0"))
        await q.close()
        flow = await q.get()
        assert flow is not None and flow.id == "f-1"
        assert await q.get() is None

    @pytest.mark.asyncio
    async def test_empty_queue_returns_sentinel_only(self):
        q = FlowQueue()
        await q.close()
        assert await q.get() is None


class TestFlowQueueQsize:
    @pytest.mark.asyncio
    async def test_qsize_tracks_items(self):
        q = FlowQueue()
        assert q.qsize() == 0
        await q.put(_make_flow("f-1"))
        assert q.qsize() == 1
        await q.put(_make_flow("f-2"))
        assert q.qsize() == 2
        await q.get()
        assert q.qsize() == 1


class TestFlowQueueBackpressure:
    @pytest.mark.asyncio
    async def test_bounded_queue_blocks_on_full(self):
        q = FlowQueue(maxsize=2)
        await q.put(_make_flow("f-1"))
        await q.put(_make_flow("f-2"))
        # Queue is full (maxsize=2), put should block
        put_completed = False

        async def delayed_put():
            nonlocal put_completed
            await q.put(_make_flow("f-3"))
            put_completed = True

        task = asyncio.create_task(delayed_put())
        await asyncio.sleep(0.05)
        assert not put_completed, "put should block when queue is full"

        # Drain one item to unblock
        await q.get()
        await asyncio.sleep(0.05)
        assert put_completed, "put should complete after space freed"
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    @pytest.mark.asyncio
    async def test_unbounded_queue_does_not_block(self):
        q = FlowQueue()  # maxsize=0 means unbounded
        for i in range(100):
            await q.put(_make_flow(f"f-{i}"))
        assert q.qsize() == 100
