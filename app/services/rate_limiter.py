"""Per-IP sliding-window rate limiter middleware."""

import math
import time
from collections import deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.config import settings

_EXEMPT_PATHS = frozenset({"/", "/docs", "/redoc", "/swagger", "/openapi.json"})


class SlidingWindowRateLimiter:
    """In-memory per-IP sliding-window rate limiter."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}

    def check(
        self, key: str, limit: int, window_seconds: int
    ) -> tuple[bool, int, int]:
        """Record a request for `key` and return (allowed, remaining, retry_after)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        timestamps = self._hits.setdefault(key, deque())

        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()

        if len(timestamps) >= limit:
            retry_after = max(1, math.ceil(timestamps[0] + window_seconds - now))
            return False, 0, retry_after

        timestamps.append(now)
        remaining = max(0, limit - len(timestamps))
        return True, remaining, 0

    def clear(self) -> None:
        """Reset all tracked client windows."""
        self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def _extract_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        first_ip = forwarded_for.split(",")[0].strip()
        if first_ip:
            return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Apply per-IP rate limiting to API endpoints and attach X-RateLimit-* headers."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if not settings.rate_limit_enabled or request.url.path in _EXEMPT_PATHS:
            return await call_next(request)

        client_ip = _extract_client_ip(request)
        limit = settings.rate_limit_requests
        window = settings.rate_limit_window_seconds

        allowed, remaining, retry_after = rate_limiter.check(client_ip, limit, window)
        if not allowed:
            return JSONResponse(
                status_code=429,
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                },
                content={
                    "error": {
                        "code": "rate_limited",
                        "message": (
                            f"Rate limit exceeded ({limit} requests per {window}s). "
                            f"Retry in {retry_after}s."
                        ),
                    }
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
