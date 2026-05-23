"""Redis sliding-window rate limiter with per-endpoint rules (spec §9.5, §11)."""

from __future__ import annotations

import logging
import time
import uuid as _uuid
from dataclasses import dataclass

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

_log = logging.getLogger(__name__)

_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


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


@dataclass(frozen=True)
class RateLimitRule:
    path_prefix: str
    max_requests: int
    window_seconds: int
    methods: frozenset[str] = _MUTATING_METHODS
    name: str = ""
    exact: bool = False


DEFAULT_RULES: list[RateLimitRule] = [
    RateLimitRule(
        path_prefix="/auth",
        max_requests=10,
        window_seconds=60,
        methods=frozenset({"POST"}),
        name="auth",
    ),
    RateLimitRule(
        path_prefix="/projects",
        max_requests=5,
        window_seconds=3600,
        methods=frozenset({"POST"}),
        name="project-create",
        exact=True,
    ),
]

FALLBACK_RULE = RateLimitRule(
    path_prefix="",
    max_requests=60,
    window_seconds=60,
    name="default",
)


def _path_matches(path: str, rule: RateLimitRule) -> bool:
    prefix = rule.path_prefix
    if rule.exact:
        return path == prefix or path == prefix + "/"
    if not path.startswith(prefix):
        return False
    rest = path[len(prefix) :]
    return rest == "" or rest.startswith("/")


def match_rule(
    path: str,
    method: str,
    rules: list[RateLimitRule],
    fallback: RateLimitRule = FALLBACK_RULE,
) -> RateLimitRule | None:
    candidates = [r for r in rules if method in r.methods and _path_matches(path, r)]
    if candidates:
        return max(candidates, key=lambda r: len(r.path_prefix))
    if method in fallback.methods:
        return fallback
    return None


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        *,
        rules: list[RateLimitRule] | None = None,
        fallback: RateLimitRule = FALLBACK_RULE,
    ) -> None:
        super().__init__(app)
        self._rules = rules if rules is not None else list(DEFAULT_RULES)
        self._fallback = fallback

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        rule = match_rule(request.url.path, request.method, self._rules, self._fallback)
        if rule is None:
            return await call_next(request)
        try:
            redis = request.app.state.redis
            limiter = RateLimiter(
                redis, max_requests=rule.max_requests, window_seconds=rule.window_seconds
            )
            client_ip = request.client.host if request.client else "unknown"
            allowed, remaining = await limiter.check(f"rate:{client_ip}:{rule.name}")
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
