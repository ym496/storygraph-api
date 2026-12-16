"""TTL cache with bounded in-memory LRU fallback and optional Redis backend."""

import json
import logging
import time
from collections import OrderedDict
from typing import Any

from app.config import settings
from app.schemas.book import BookData, BookSummary, Pagination

logger = logging.getLogger("uvicorn.error")


class InMemoryTTLCache:
    """Bounded process-local LRU + TTL cache."""

    def __init__(self, max_entries: int = 1000) -> None:
        self._max_entries = max(1, max_entries)
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()

    def get(self, key: str) -> Any | None:
        """Return cached value if present and unexpired, otherwise None."""
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return value

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        """Store a value with a relative TTL in seconds, evicting LRU if full."""
        if ttl_seconds <= 0:
            self._store.pop(key, None)
            return
        if key in self._store:
            self._store.move_to_end(key)
        elif len(self._store) >= self._max_entries:
            self._store.popitem(last=False)
        self._store[key] = (time.monotonic() + ttl_seconds, value)

    def clear(self) -> None:
        """Remove all entries from the cache."""
        self._store.clear()

    def __len__(self) -> int:
        return len(self._store)


def _encode_value(value: Any) -> str:
    if isinstance(value, BookData):
        payload: Any = {"__type__": "BookData", "data": value.model_dump()}
    elif (
        isinstance(value, tuple)
        and len(value) == 2
        and isinstance(value[0], list)
        and isinstance(value[1], Pagination)
    ):
        payload = {
            "__type__": "BookListPage",
            "items": [item.model_dump() for item in value[0]],
            "pagination": value[1].model_dump(),
        }
    else:
        payload = value
    return json.dumps(payload)


def _decode_value(raw: str) -> Any:
    payload = json.loads(raw)
    if isinstance(payload, dict):
        kind = payload.get("__type__")
        if kind == "BookData":
            return BookData.model_validate(payload["data"])
        if kind == "BookListPage":
            items = [BookSummary.model_validate(i) for i in payload["items"]]
            pagination = Pagination.model_validate(payload["pagination"])
            return (items, pagination)
    return payload


def _normalize_redis_url(raw_url: str) -> str:
    url = raw_url.strip().strip('"').strip("'")
    if "upstash.io" in url and url.startswith("redis://"):
        url = "rediss://" + url[len("redis://") :]
    return url


class RedisTTLCache:
    """Redis-backed TTL cache with automatic fallback to bounded in-memory LRU."""

    def __init__(self, redis_url: str, fallback: InMemoryTTLCache) -> None:
        self._fallback = fallback
        self._client: Any = None
        normalized_url = _normalize_redis_url(redis_url)
        try:
            import redis  # type: ignore[import-not-found]

            client = redis.from_url(
                normalized_url,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
            )
            client.ping()
            self._client = client
            logger.info("Connected to Redis cache backend.")
        except Exception as exc:
            logger.warning("Redis unavailable, falling back to in-memory cache: %s", exc)
            self._client = None

    def get(self, key: str) -> Any | None:
        """Fetch and decode cached value from Redis, falling back to memory."""
        if self._client is not None:
            try:
                raw = self._client.get(key)
                if raw is not None:
                    return _decode_value(raw)
                return None
            except Exception as exc:
                logger.warning("Redis GET failed for %s: %s", key, exc)
        return self._fallback.get(key)

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        """Encode and store value in Redis with TTL, falling back to memory."""
        if ttl_seconds <= 0:
            return
        if self._client is not None:
            try:
                self._client.setex(key, ttl_seconds, _encode_value(value))
                return
            except Exception as exc:
                logger.warning("Redis SETEX failed for %s: %s", key, exc)
        self._fallback.set(key, value, ttl_seconds)

    def clear(self) -> None:
        """Clear fallback cache (avoids flushing shared Redis DBs)."""
        self._fallback.clear()


def build_cache() -> InMemoryTTLCache | RedisTTLCache:
    """Instantiate Redis cache if REDIS_URL is configured, else bounded memory LRU."""
    memory_cache = InMemoryTTLCache(max_entries=settings.cache_max_entries)
    if settings.redis_url:
        return RedisTTLCache(settings.redis_url, fallback=memory_cache)
    return memory_cache


cache = build_cache()


def cache_control_header(
    ttl_seconds: int,
    *,
    enabled: bool | None = None,
    private: bool = False,
) -> str:
    """Return a Cache-Control header value respecting cache state and scope."""
    is_enabled = settings.cache_enabled if enabled is None else enabled
    if not is_enabled:
        return "no-store"
    visibility = "private" if private else "public"
    return f"{visibility}, max-age={ttl_seconds}"
