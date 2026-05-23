"""Tests for Redis-based job cancellation."""

from __future__ import annotations

from unittest.mock import AsyncMock, Mock

import pytest

from e2e_agent.service.workers.cancel import (
    CANCEL_KEY_PREFIX,
    CANCEL_TTL,
    clear_cancel,
    is_cancelled,
    request_cancel,
    watch_cancel,
)


@pytest.fixture
def mock_redis():
    r = AsyncMock()
    r.set = AsyncMock()
    r.exists = AsyncMock(return_value=0)
    r.delete = AsyncMock()
    return r


class TestRequestCancel:
    async def test_sets_redis_key(self, mock_redis):
        await request_cancel(mock_redis, "j1")
        mock_redis.set.assert_called_once_with(f"{CANCEL_KEY_PREFIX}j1", "1", ex=CANCEL_TTL)


class TestIsCancelled:
    async def test_returns_false_when_not_set(self, mock_redis):
        mock_redis.exists = AsyncMock(return_value=0)
        assert await is_cancelled(mock_redis, "j1") is False

    async def test_returns_true_when_set(self, mock_redis):
        mock_redis.exists = AsyncMock(return_value=1)
        assert await is_cancelled(mock_redis, "j1") is True


class TestClearCancel:
    async def test_deletes_redis_key(self, mock_redis):
        await clear_cancel(mock_redis, "j1")
        mock_redis.delete.assert_called_once_with(f"{CANCEL_KEY_PREFIX}j1")


class TestWatchCancel:
    async def test_calls_callback_when_cancelled(self, mock_redis):
        mock_redis.exists = AsyncMock(side_effect=[0, 0, 1])
        callback = Mock()
        await watch_cancel(mock_redis, "j1", callback, interval=0.01)
        callback.assert_called_once()

    async def test_returns_immediately_if_already_cancelled(self, mock_redis):
        mock_redis.exists = AsyncMock(return_value=1)
        callback = Mock()
        await watch_cancel(mock_redis, "j1", callback, interval=0.01)
        callback.assert_called_once()
