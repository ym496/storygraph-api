"""Tests for bounded LRU cache, Redis serialization, and shared HTTP client lifespan."""

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.book import BookData, BookSummary, Pagination
from app.services.cache import (
    InMemoryTTLCache,
    _decode_value,
    _encode_value,
    _normalize_redis_url,
)
from app.services.http_client import get_http_client


def test_in_memory_cache_lru_eviction() -> None:
    """Least-recently-used entry is evicted once max_entries is reached."""
    lru = InMemoryTTLCache(max_entries=2)
    lru.set("a", 1, 60)
    lru.set("b", 2, 60)
    # Access "a" so "b" becomes least recently used
    assert lru.get("a") == 1
    lru.set("c", 3, 60)

    assert len(lru) == 2
    assert lru.get("b") is None
    assert lru.get("a") == 1
    assert lru.get("c") == 3


def test_cache_json_roundtrip_for_redis() -> None:
    """BookData and (list[BookSummary], Pagination) serialize/deserialize cleanly."""
    book = BookData(book_id="id-1", title="Dune", authors=["Frank Herbert"])
    decoded_book = _decode_value(_encode_value(book))
    assert decoded_book == book

    page_tuple = (
        [BookSummary(book_id="id-1", title="Dune", authors=["Frank Herbert"])],
        Pagination(page=1, count=1, has_next_page=False),
    )
    decoded_page = _decode_value(_encode_value(page_tuple))
    assert decoded_page == page_tuple


def test_shared_http_client_lifespan() -> None:
    """FastAPI lifespan initializes and closes the shared httpx.AsyncClient."""
    with TestClient(app) as client:
        shared = get_http_client()
        assert shared is not None
        assert not shared.is_closed
        assert client.get("/docs").status_code == 200

    assert get_http_client() is None


def test_normalize_redis_url_upgrades_upstash_tls() -> None:
    """Upstash URLs strip quotes/whitespace and enforce rediss:// TLS."""
    assert (
        _normalize_redis_url(' "redis://default:pw@my-db.upstash.io:6379" ')
        == "rediss://default:pw@my-db.upstash.io:6379"
    )
    assert (
        _normalize_redis_url("rediss://default:pw@my-db.upstash.io:6379")
        == "rediss://default:pw@my-db.upstash.io:6379"
    )
