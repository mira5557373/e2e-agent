"""Redis sliding-window rate limiter for mutating endpoints (spec §11)."""

from __future__ import annotations

import logging
import time
import uuid as _uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

_log = logging.getLogger(__name__)


class RateLimiter:
    def __init__(self, redis, *, max_requests: int = 60, window_seconds: int = 60) -> None:
        self._redis = redis
        self._max_requests = max_requests
        self._window = window_seconds

    async def check(self, key: str) -> tuple[bool, int]:
        now = time.time()
        window_start = now - self._window
        member = f"{now}:{_uuid.uuid4().hex[:8]}"
        pipe = self._redis.pipeline()
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zadd(key, {member: now})
        pipe.zcard(key)
        pipe.expire(key, self._window)
        results = await pipe.execute()
        count = results[2]
        allowed = count <= self._max_requests
        remaining = max(0, self._max_requests - count)
        return allowed, remaining


_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, *, max_requests: int = 60, window_seconds: int = 60) -> None:
        super().__init__(app)
        self._max_requests = max_requests
        self._window = window_seconds

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        if request.method in _MUTATING_METHODS:
            try:
                redis = request.app.state.redis
                limiter = RateLimiter(
                    redis, max_requests=self._max_requests, window_seconds=self._window
                )
                client_ip = request.client.host if request.client else "unknown"
                allowed, remaining = await limiter.check(f"rate:{client_ip}")
                if not allowed:
                    return JSONResponse(
                        status_code=429,
                        content={"error": "rate limit exceeded"},
                    )
                response = await call_next(request)
                response.headers["X-RateLimit-Remaining"] = str(remaining)
                return response
            except Exception:
                _log.warning("rate limiter unavailable, failing open")
                return await call_next(request)
        return await call_next(request)
