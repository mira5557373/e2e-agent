"""Tests for Redis sliding-window rate limiter (spec §11)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock


class TestRateLimiter:
    async def test_allows_under_limit(self):
        from e2e_agent.service.auth.rate_limit import RateLimiter

        redis = MagicMock()
        pipe = MagicMock()
        pipe.execute = AsyncMock(return_value=[0, 0, 1, True])
        redis.pipeline.return_value = pipe

        limiter = RateLimiter(redis, max_requests=5, window_seconds=60)
        allowed, remaining = await limiter.check("ip:1.2.3.4")
        assert allowed is True
        assert remaining == 4

    async def test_blocks_over_limit(self):
        from e2e_agent.service.auth.rate_limit import RateLimiter

        redis = MagicMock()
        pipe = MagicMock()
        pipe.execute = AsyncMock(return_value=[0, 0, 6, True])
        redis.pipeline.return_value = pipe

        limiter = RateLimiter(redis, max_requests=5, window_seconds=60)
        allowed, remaining = await limiter.check("ip:1.2.3.4")
        assert allowed is False
        assert remaining == 0

    async def test_exact_limit_allowed(self):
        from e2e_agent.service.auth.rate_limit import RateLimiter

        redis = MagicMock()
        pipe = MagicMock()
        pipe.execute = AsyncMock(return_value=[0, 0, 5, True])
        redis.pipeline.return_value = pipe

        limiter = RateLimiter(redis, max_requests=5, window_seconds=60)
        allowed, _ = await limiter.check("ip:1.2.3.4")
        assert allowed is True

    async def test_pipeline_operations(self):
        from e2e_agent.service.auth.rate_limit import RateLimiter

        redis = MagicMock()
        pipe = MagicMock()
        pipe.execute = AsyncMock(return_value=[0, 0, 1, True])
        redis.pipeline.return_value = pipe

        limiter = RateLimiter(redis, max_requests=60, window_seconds=60)
        await limiter.check("ip:test")

        pipe.zremrangebyscore.assert_called_once()
        pipe.zadd.assert_called_once()
        pipe.zcard.assert_called_once()
        pipe.expire.assert_called_once()

    async def test_custom_window(self):
        from e2e_agent.service.auth.rate_limit import RateLimiter

        redis = MagicMock()
        pipe = MagicMock()
        pipe.execute = AsyncMock(return_value=[0, 0, 1, True])
        redis.pipeline.return_value = pipe

        limiter = RateLimiter(redis, max_requests=10, window_seconds=120)
        await limiter.check("ip:test")
        pipe.expire.assert_called_once_with("ip:test", 120)
