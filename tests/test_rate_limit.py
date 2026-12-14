"""Tests for per-IP rate limiting middleware (30 requests/minute)."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.cache import cache
from app.services.rate_limiter import rate_limiter
from tests.test_books import SAMPLE_MAIN_HTML, SAMPLE_REVIEWS_HTML, SAMPLE_WARNINGS_HTML

client = TestClient(app)


def test_rate_limit_allows_30_and_blocks_31st(monkeypatch) -> None:
    """Allows 30 requests per minute per IP and returns 429 on the 31st."""
    cache.clear()
    rate_limiter.clear()

    async def fake_fetch_book_pages(book_id: str) -> dict[str, str]:
        return {
            "main": SAMPLE_MAIN_HTML,
            "community_reviews": SAMPLE_REVIEWS_HTML,
            "content_warnings": SAMPLE_WARNINGS_HTML,
        }

    monkeypatch.setattr("app.routers.books.fetch_book_pages", fake_fetch_book_pages)

    headers = {"X-Forwarded-For": "203.0.113.10"}
    for i in range(30):
        res = client.get("/v1/books/c9f2f56a-ec66-416f-9b4e-1dce00540e22", headers=headers)
        assert res.status_code == 200
        assert res.headers["x-ratelimit-limit"] == "30"
        assert res.headers["x-ratelimit-remaining"] == str(29 - i)

    blocked = client.get("/v1/books/c9f2f56a-ec66-416f-9b4e-1dce00540e22", headers=headers)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert int(blocked.headers["retry-after"]) >= 1
    assert blocked.headers["x-ratelimit-remaining"] == "0"

    # A different IP still has its own 30-request quota
    other_ip = client.get(
        "/v1/books/c9f2f56a-ec66-416f-9b4e-1dce00540e22",
        headers={"X-Forwarded-For": "203.0.113.11"},
    )
    assert other_ip.status_code == 200
    assert other_ip.headers["x-ratelimit-remaining"] == "29"


def test_docs_are_exempt_from_rate_limit() -> None:
    """Documentation routes should never be blocked by rate limits."""
    rate_limiter.clear()
    headers = {"X-Forwarded-For": "203.0.113.99"}
    for _ in range(35):
        assert client.get("/docs", headers=headers).status_code == 200
        assert client.get("/openapi.json", headers=headers).status_code == 200
