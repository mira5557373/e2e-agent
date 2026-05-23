"""Tests for worker heartbeat liveness."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from e2e_agent.service.workers.heartbeat import HEARTBEAT_PREFIX, Heartbeat


@pytest.fixture
def mock_redis():
    r = AsyncMock()
    r.setex = AsyncMock()
    return r


class TestHeartbeat:
    async def test_start_sends_heartbeat(self, mock_redis):
        hb = Heartbeat(redis=mock_redis, job_id="j1", interval=0.01, ttl=90)
        await hb.start()
        await asyncio.sleep(0.05)
        await hb.stop()
        assert mock_redis.setex.call_count >= 1

    async def test_heartbeat_key_pattern(self, mock_redis):
        hb = Heartbeat(redis=mock_redis, job_id="j1", interval=0.01, ttl=90)
        await hb.start()
        await asyncio.sleep(0.03)
        await hb.stop()
        key = mock_redis.setex.call_args[0][0]
        assert key == f"{HEARTBEAT_PREFIX}j1"

    async def test_heartbeat_ttl(self, mock_redis):
        hb = Heartbeat(redis=mock_redis, job_id="j1", interval=0.01, ttl=90)
        await hb.start()
        await asyncio.sleep(0.03)
        await hb.stop()
        ttl = mock_redis.setex.call_args[0][1]
        assert ttl == 90

    async def test_stop_cancels_loop(self, mock_redis):
        hb = Heartbeat(redis=mock_redis, job_id="j1", interval=0.01, ttl=90)
        await hb.start()
        await asyncio.sleep(0.05)
        await hb.stop()
        count = mock_redis.setex.call_count
        await asyncio.sleep(0.05)
        assert mock_redis.setex.call_count == count

    async def test_key_property(self, mock_redis):
        hb = Heartbeat(redis=mock_redis, job_id="j1")
        assert hb.key == f"{HEARTBEAT_PREFIX}j1"

    async def test_default_interval_and_ttl(self, mock_redis):
        hb = Heartbeat(redis=mock_redis, job_id="j1")
        assert hb._interval == 30
        assert hb._ttl == 90
