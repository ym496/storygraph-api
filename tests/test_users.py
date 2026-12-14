"""Unit and route tests for StoryGraph user reading list endpoints."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.cache import cache

client = TestClient(app)

SAMPLE_USER_BOOKS_HTML = """
<!DOCTYPE html>
<html>
  <head><title>nadia's Books Read | The StoryGraph</title></head>
  <body>
    <div class="book-pane break-words" data-book-id="0ef7cd42-53e0-4a7b-8e9d-71d9ab9e69ed">
      <div class="hidden md:block">
        <div class="book-cover">
          <img src="https://cdn.thestorygraph.com/strange-houses" alt="cover" />
        </div>
        <div class="book-title-author-and-series">
          <h3><a href="/books/0ef7cd42-53e0-4a7b-8e9d-71d9ab9e69ed">Strange Houses</a></h3>
          <p><a href="/authors/1">Uketsu</a>, <a href="/authors/2">Jim Rion</a></p>
        </div>
        <p class="text-xs">
          <span class="toggle-edition-info-link">176 pages • paperback • 2021</span>
        </p>
        <div class="hidden edition-info">
          <p><span class="font-semibold">ISBN/UID:</span> 9781805335375</p>
          <p><span class="font-semibold">Language:</span> English</p>
          <p><span class="font-semibold">Original Pub Year:</span> 2021</p>
        </div>
        <div class="hidden md:block md:mt-2">
          <span class="inline-block">mystery</span>
          <span class="inline-block">thriller</span>
        </div>
      </div>
    </div>
    <a href="/books-read/nadia?page=2">More...</a>
  </body>
</html>
"""

PRIVATE_PROFILE_HTML = """
<!DOCTYPE html>
<html>
  <head><title>private_user | The StoryGraph</title></head>
  <body><p>private_user's profile is private</p></body>
</html>
"""

USER_NOT_FOUND_HTML = """
<!DOCTYPE html>
<html>
  <head><title>Not Found | The StoryGraph</title></head>
  <body><p>Sorry, that page doesn't exist!</p></body>
</html>
"""


def test_user_shelves_success_and_public_cache(monkeypatch) -> None:
    """All 3 shelf routes work, forward page params, and cache unauthenticated hits."""
    cache.clear()
    calls: list[tuple[str, int, str | None]] = []

    async def fake_fetch_user_list_page(
        username: str, shelf: str, page: int = 1, cookie: str | None = None
    ) -> str:
        calls.append((shelf, page, cookie))
        return SAMPLE_USER_BOOKS_HTML

    monkeypatch.setattr(
        "app.routers.users.fetch_user_list_page", fake_fetch_user_list_page
    )

    for shelf in ("currently-reading", "to-read", "books-read"):
        res = client.get(f"/v1/users/nadia/{shelf}")
        assert res.status_code == 200
        body = res.json()
        assert body["username"] == "nadia"
        assert body["shelf"] == shelf
        assert body["meta"]["cached"] is False
        assert body["pagination"] == {"page": 1, "count": 1, "has_next_page": True}
        assert body["data"][0]["title"] == "Strange Houses"
        assert body["data"][0]["authors"] == ["Uketsu", "Jim Rion"]
        assert "max-age=" in res.headers["cache-control"]

    # Second hit on books-read should come from cache
    res_cached = client.get("/v1/users/nadia/books-read")
    assert res_cached.status_code == 200
    assert res_cached.json()["meta"]["cached"] is True
    assert len(calls) == 3


def test_user_shelf_with_cookie_isolated_private_cache(monkeypatch) -> None:
    """Authenticated requests cache privately per cookie and never leak across callers."""
    cache.clear()
    received_cookies: list[dict[str, str] | None] = []

    async def fake_fetch_html(url: str, cookies=None) -> str:
        received_cookies.append(cookies)
        return SAMPLE_USER_BOOKS_HTML

    monkeypatch.setattr("app.services.users_scraper.fetch_html", fake_fetch_html)

    headers_a = {"X-Storygraph-Cookie": "secret-token-a"}
    headers_b = {"X-Storygraph-Cookie": "secret-token-b"}

    res1 = client.get("/v1/users/myuser/to-read?page=2", headers=headers_a)
    res2 = client.get("/v1/users/myuser/to-read?page=2", headers=headers_a)
    res_other = client.get("/v1/users/myuser/to-read?page=2", headers=headers_b)

    assert res1.status_code == 200
    assert res2.status_code == 200
    assert res_other.status_code == 200
    assert res1.json()["meta"]["cached"] is False
    assert res2.json()["meta"]["cached"] is True
    assert res_other.json()["meta"]["cached"] is False
    assert res1.headers["cache-control"] == "private, max-age=300"
    assert res_other.headers["cache-control"] == "private, max-age=300"
    assert received_cookies == [
        {"remember_user_token": "secret-token-a"},
        {"remember_user_token": "secret-token-b"},
    ]


def test_user_shelf_private_profile_and_not_found(monkeypatch) -> None:
    """Private profiles return 403 and missing users return 404."""
    cache.clear()

    async def fake_fetch_user_list_page(
        username: str, shelf: str, page: int = 1, cookie: str | None = None
    ) -> str:
        return PRIVATE_PROFILE_HTML if username == "privateuser" else USER_NOT_FOUND_HTML

    monkeypatch.setattr(
        "app.routers.users.fetch_user_list_page", fake_fetch_user_list_page
    )

    res_priv = client.get("/v1/users/privateuser/currently-reading")
    assert res_priv.status_code == 403
    assert res_priv.json()["error"]["code"] == "private_profile"

    res_404 = client.get("/v1/users/missinguser/books-read")
    assert res_404.status_code == 404
    assert res_404.json()["error"]["code"] == "user_not_found"
