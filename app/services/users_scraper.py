"""HTTP scraper for StoryGraph user reading list pages."""

from urllib.parse import quote, urlencode

from app.config import settings
from app.services.http_client import build_auth_cookies, fetch_html

VALID_SHELVES = frozenset({"currently-reading", "to-read", "books-read"})


async def fetch_user_list_page(
    username: str,
    shelf: str,
    page: int = 1,
    cookie: str | None = None,
) -> str:
    """Fetch a StoryGraph user's reading list page."""
    if shelf not in VALID_SHELVES:
        raise ValueError(f"Unsupported shelf: {shelf!r}")

    safe_user = quote(username.strip(), safe="")
    url = f"{settings.storygraph_base_url}/{shelf}/{safe_user}"
    if page > 1:
        url = f"{url}?{urlencode({'page': page})}"

    return await fetch_html(url, cookies=build_auth_cookies(cookie))
