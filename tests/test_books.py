"""Unit and route tests for book parsing and GET /v1/books/{book_id}."""

from dataclasses import replace

from fastapi.testclient import TestClient

from app.config import settings
from app.exceptions import BookNotFoundError
from app.main import app
from app.services.cache import cache

client = TestClient(app)

SAMPLE_MAIN_HTML = r"""
<!DOCTYPE html>
<html>
  <head><title>Frankenstein: The 1818 Text by Mary Shelley | The StoryGraph</title></head>
  <body>
    <div class="book-cover">
      <img src="https://cdn.thestorygraph.com/example-cover" alt="cover" />
    </div>
    <div class="book-title-author-and-series">
      <h3 class="font-semibold text-2xl md:w-11/12 inline items-center">
        Frankenstein: The 1818 Text
      </h3>
      <p class="font-body font-medium mb-1">
        <a href="/authors/1">Mary Shelley</a>
        <span class="font-normal">with</span>
        <a href="/authors/2">Charlotte Gordon</a>
      </p>
    </div>
    <p class="text-sm font-light text-darkestGrey dark:text-grey mt-1">
      <span class="toggle-edition-info-link">280 pages</span>
      <span class="toggle-edition-info-link">
        <span> • </span>paperback<span><span> • </span>first pub 1818</span>
      </span>
    </p>
    <div class="book-page-tag-section">
      <span>classics</span>
      <span>horror</span>
      <span>classics</span>
    </div>
    <p class="trix-content mt-3">Mary Shelley's classic novel...</p>
    <script>
      $('.read-more-btn').on('click', function(e) {
        e.preventDefault()
        $(this).parent().parent().html('<h4 class="section-heading">Description</h4><div class="trix-content mt-3"><div>Mary Shelley\'s classic novel.<\/div><div>Full 1818 text.<\/div></div>')
      })
    </script>
  </body>
</html>
"""

SAMPLE_REVIEWS_HTML = """
<html><body><span class="average-star-rating">3.91</span></body></html>
"""

SAMPLE_WARNINGS_HTML = """
<html><body>
  <div class="standard-pane"><p>Author warnings</p></div>
  <div class="standard-pane">
    <p class="my-2 font-semibold">Graphic</p>
    <div><a href="/cw/1">Death (522)</a></div>
    <p class="my-2 font-semibold">Moderate</p>
    <div><a href="/cw/2">Grief (271)</a></div>
    <p class="my-2 font-semibold">Minor</p>
    <div><a href="/cw/3">Blood (42)</a></div>
  </div>
</body></html>
"""

NOT_FOUND_HTML = """
<!DOCTYPE html>
<html>
  <head><title>Book Not Found | The StoryGraph</title></head>
  <body><p>Sorry, that book doesn't exist! 😔</p></body>
</html>
"""

def test_get_book_success_and_cache(monkeypatch) -> None:
    """GET /v1/books/{id} returns parsed book data and caches subsequent hits."""
    cache.clear()
    fetch_calls = 0

    async def fake_fetch_book_pages(book_id: str) -> dict[str, str]:
        nonlocal fetch_calls
        fetch_calls += 1
        return {
            "main": SAMPLE_MAIN_HTML,
            "community_reviews": SAMPLE_REVIEWS_HTML,
            "content_warnings": SAMPLE_WARNINGS_HTML,
        }

    monkeypatch.setattr("app.routers.books.fetch_book_pages", fake_fetch_book_pages)

    res1 = client.get("/v1/books/c9f2f56a-ec66-416f-9b4e-1dce00540e22")
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["meta"]["cached"] is False
    data = body1["data"]
    assert data["title"] == "Frankenstein: The 1818 Text"
    assert data["authors"] == ["Mary Shelley", "Charlotte Gordon"]
    assert data["pages"] == 280
    assert data["first_pub"] == "1818"
    assert data["tags"] == ["classics", "horror"]
    assert data["average_rating"] == 3.91
    assert data["cover_url"] == "https://cdn.thestorygraph.com/example-cover"
    assert data["description"] == {
        "short": "Mary Shelley's classic novel...",
        "long": "Mary Shelley's classic novel.\nFull 1818 text.",
    }
    assert data["warnings"] == {
        "graphic": ["Death"],
        "moderate": ["Grief"],
        "minor": ["Blood"],
    }
    assert "max-age=" in res1.headers["cache-control"]

    # Second request should hit cache without calling fetch_book_pages again
    res2 = client.get("/v1/books/c9f2f56a-ec66-416f-9b4e-1dce00540e22")
    assert res2.status_code == 200
    assert res2.json()["meta"]["cached"] is True
    assert fetch_calls == 1


def test_get_book_not_found(monkeypatch) -> None:
    """GET /v1/books/{id} returns 404 when StoryGraph serves the Book Not Found page."""
    cache.clear()

    async def fake_fetch_book_pages(book_id: str) -> dict[str, str]:
        return {
            "main": NOT_FOUND_HTML,
            "community_reviews": "",
            "content_warnings": "",
        }

    monkeypatch.setattr("app.routers.books.fetch_book_pages", fake_fetch_book_pages)

    res = client.get("/v1/books/00000000-0000-0000-0000-000000000000")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "book_not_found"


def test_get_book_not_found_does_not_leak_subpage_url(monkeypatch) -> None:
    """When /books/{id} returns 200 not-found HTML and /community_reviews 404s, message stays clean."""
    cache.clear()

    async def fake_fetch_html(url: str, cookies=None) -> str:
        if url.endswith("/community_reviews") or url.endswith("/content_warnings"):
            raise BookNotFoundError(f"Resource not found at {url}")
        return NOT_FOUND_HTML

    monkeypatch.setattr("app.services.books_scraper.fetch_html", fake_fetch_html)

    bad_id = "c9f2f56a-ec66-416f-9b4e-1dce00540e2"
    res = client.get(f"/v1/books/{bad_id}")
    assert res.status_code == 404
    assert res.json() == {
        "error": {
            "code": "book_not_found",
            "message": f"Book '{bad_id}' was not found.",
        }
    }


def test_get_book_inline_description_fallback(monkeypatch) -> None:
    """Uses visible .trix-content for both short and long when no read-more script exists."""
    cache.clear()
    inline_html = (
        SAMPLE_MAIN_HTML.split("<script>")[0]
        + "</body></html>"
    )

    async def fake_fetch_book_pages(book_id: str) -> dict[str, str]:
        return {
            "main": inline_html,
            "community_reviews": SAMPLE_REVIEWS_HTML,
            "content_warnings": SAMPLE_WARNINGS_HTML,
        }

    monkeypatch.setattr("app.routers.books.fetch_book_pages", fake_fetch_book_pages)

    res = client.get("/v1/books/inline-book")
    assert res.status_code == 200
    assert res.json()["data"]["description"] == {
        "short": "Mary Shelley's classic novel...",
        "long": "Mary Shelley's classic novel...",
    }


def test_get_book_cache_disabled(monkeypatch) -> None:
    """When cache_enabled is False, responses bypass cache and set Cache-Control: no-store."""
    cache.clear()
    fetch_calls = 0

    async def fake_fetch_book_pages(book_id: str) -> dict[str, str]:
        nonlocal fetch_calls
        fetch_calls += 1
        return {
            "main": SAMPLE_MAIN_HTML,
            "community_reviews": SAMPLE_REVIEWS_HTML,
            "content_warnings": SAMPLE_WARNINGS_HTML,
        }

    monkeypatch.setattr("app.routers.books.fetch_book_pages", fake_fetch_book_pages)
    monkeypatch.setattr(
        "app.routers.books.settings", replace(settings, cache_enabled=False)
    )

    res1 = client.get("/v1/books/no-cache-book")
    res2 = client.get("/v1/books/no-cache-book")
    assert res1.status_code == 200
    assert res2.status_code == 200
    assert res1.json()["meta"]["cached"] is False
    assert res2.json()["meta"]["cached"] is False
    assert res1.headers["cache-control"] == "no-store"
    assert res2.headers["cache-control"] == "no-store"
    assert fetch_calls == 2
