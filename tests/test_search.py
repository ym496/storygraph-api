"""Unit and route tests for StoryGraph book search (GET /v1/search)."""

from dataclasses import replace

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services.cache import cache

client = TestClient(app)

SAMPLE_SEARCH_HTML = """
<!DOCTYPE html>
<html>
  <body>
    <div class="book-pane break-words" data-book-id="c9f2f56a-ec66-416f-9b4e-1dce00540e22">
      <div class="hidden md:block">
        <div class="book-cover">
          <img src="https://cdn.thestorygraph.com/cover1" alt="cover" />
        </div>
        <div class="book-title-author-and-series">
          <h3><a href="/books/c9f2f56a-ec66-416f-9b4e-1dce00540e22">Frankenstein: The 1818 Text</a></h3>
          <p><a href="/authors/1">Mary Shelley</a></p>
        </div>
        <p class="text-xs">
          <span class="toggle-edition-info-link">280 pages • paperback • 1818</span>
        </p>
        <div class="hidden edition-info">
          <p><span class="font-semibold">ISBN/UID:</span> 9780143131847</p>
          <p><span class="font-semibold">Language:</span> English</p>
          <p><span class="font-semibold">Original Pub Year:</span> 1818</p>
        </div>
        <div class="hidden md:block md:mt-2">
          <span class="inline-block text-xs text-teal-700">classics</span>
          <span class="inline-block text-xs text-pink-500">horror</span>
        </div>
        <span class="inline-block">Expand dropdown menu</span>
      </div>
      <div class="md:hidden">
        <div class="book-title-author-and-series">
          <h3><a href="/books/c9f2f56a-ec66-416f-9b4e-1dce00540e22">Frankenstein: The 1818 Text</a></h3>
        </div>
      </div>
    </div>
    <a href="/browse?search_term=frankenstein&page=2">More...</a>
  </body>
</html>
"""

EMPTY_SEARCH_HTML = """
<!DOCTYPE html>
<html><body><p>No books found.</p></body></html>
"""


def test_search_books_success_and_cache(monkeypatch) -> None:
    """GET /v1/search returns deduplicated items, pagination, and caches hits."""
    cache.clear()
    fetch_calls = 0

    async def fake_fetch_search_page(
        query: str, page: int = 1, cookie: str | None = None
    ) -> str:
        nonlocal fetch_calls
        fetch_calls += 1
        assert query == "frankenstein"
        assert page == 1
        assert cookie is None
        return SAMPLE_SEARCH_HTML

    monkeypatch.setattr("app.routers.search.fetch_search_page", fake_fetch_search_page)

    res1 = client.get("/v1/search?q=frankenstein")
    assert res1.status_code == 200
    body = res1.json()
    assert body["query"] == "frankenstein"
    assert body["meta"]["cached"] is False
    assert body["pagination"] == {"page": 1, "count": 1, "has_next_page": True}
    assert body["data"] == [
        {
            "book_id": "c9f2f56a-ec66-416f-9b4e-1dce00540e22",
            "title": "Frankenstein: The 1818 Text",
            "authors": ["Mary Shelley"],
            "pages": 280,
            "first_pub": "1818",
            "isbn": "9780143131847",
            "language": "English",
            "tags": ["classics", "horror"],
            "cover_url": "https://cdn.thestorygraph.com/cover1",
        }
    ]
    assert "max-age=" in res1.headers["cache-control"]

    res2 = client.get("/v1/search?q=Frankenstein")
    assert res2.status_code == 200
    assert res2.json()["meta"]["cached"] is True
    assert fetch_calls == 1


def test_search_books_empty_results(monkeypatch) -> None:
    """GET /v1/search returns an empty list when no books match."""
    cache.clear()

    async def fake_fetch_search_page(
        query: str, page: int = 1, cookie: str | None = None
    ) -> str:
        return EMPTY_SEARCH_HTML

    monkeypatch.setattr("app.routers.search.fetch_search_page", fake_fetch_search_page)

    res = client.get("/v1/search?q=nonexistent-xyz&page=2")
    assert res.status_code == 200
    assert res.json()["data"] == []
    assert res.json()["pagination"] == {"page": 2, "count": 0, "has_next_page": False}


def test_search_books_validation_and_cache_disabled(monkeypatch) -> None:
    """Rejects blank queries with 422 and respects cache_enabled=False."""
    res_blank = client.get("/v1/search?q=%20%20%20")
    assert res_blank.status_code == 422

    cache.clear()

    async def fake_fetch_search_page(
        query: str, page: int = 1, cookie: str | None = None
    ) -> str:
        return EMPTY_SEARCH_HTML

    monkeypatch.setattr("app.routers.search.fetch_search_page", fake_fetch_search_page)
    monkeypatch.setattr(
        "app.routers.search.settings", replace(settings, cache_enabled=False)
    )

    res = client.get("/v1/search?q=dune")
    assert res.status_code == 200
    assert res.json()["meta"]["cached"] is False
    assert res.headers["cache-control"] == "no-store"


def test_search_books_with_cookie_shares_public_cache(monkeypatch) -> None:
    """Authenticated search requests forward the token and still populate shared search cache."""
    cache.clear()
    received_cookies: list[dict[str, str] | None] = []

    async def fake_fetch_html(url: str, cookies=None) -> str:
        received_cookies.append(cookies)
        return SAMPLE_SEARCH_HTML

    monkeypatch.setattr("app.services.books_scraper.fetch_html", fake_fetch_html)

    headers = {"X-Storygraph-Cookie": "user-session-xyz"}
    res1 = client.get("/v1/search?q=frankenstein", headers=headers)
    res2 = client.get("/v1/search?q=frankenstein")

    assert res1.status_code == 200
    assert res2.status_code == 200
    assert res1.json()["meta"]["cached"] is False
    assert res2.json()["meta"]["cached"] is True
    assert res1.headers["cache-control"] == "public, max-age=86400"
    assert received_cookies == [{"remember_user_token": "user-session-xyz"}]
