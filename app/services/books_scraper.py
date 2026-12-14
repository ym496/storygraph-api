"""Concurrent scraper for StoryGraph book pages."""

import asyncio
from urllib.parse import urlencode

from app.config import settings
from app.exceptions import BookNotFoundError
from app.services.http_client import build_auth_cookies, fetch_html


async def fetch_search_page(
    query: str, page: int = 1, cookie: str | None = None
) -> str:
    """Fetch a StoryGraph search results HTML page."""
    params: dict[str, str | int] = {"search_term": query}
    if page > 1:
        params["page"] = page
    url = f"{settings.storygraph_base_url}/browse?{urlencode(params)}"
    return await fetch_html(url, cookies=build_auth_cookies(cookie))


async def fetch_book_pages(book_id: str) -> dict[str, str]:
    """Fetch main book page, community reviews, and content warnings concurrently."""
    base = f"{settings.storygraph_base_url}/books/{book_id}"
    results = await asyncio.gather(
        fetch_html(base),
        fetch_html(f"{base}/community_reviews"),
        fetch_html(f"{base}/content_warnings"),
        return_exceptions=True,
    )

    main_result, reviews_result, warnings_result = results
    if isinstance(main_result, BookNotFoundError):
        raise BookNotFoundError(f"Book '{book_id}' was not found.")
    if isinstance(main_result, BaseException):
        raise main_result

    # StoryGraph returns HTTP 200 with a "Book Not Found" HTML page on /books/{id},
    # while sub-endpoints like /community_reviews return HTTP 404.
    if (
        "Book Not Found | The StoryGraph" in main_result
        or "Sorry, that book doesn't exist!" in main_result
    ):
        raise BookNotFoundError(f"Book '{book_id}' was not found.")

    if isinstance(reviews_result, BookNotFoundError) or isinstance(
        warnings_result, BookNotFoundError
    ):
        raise BookNotFoundError(f"Book '{book_id}' was not found.")
    if isinstance(reviews_result, BaseException):
        raise reviews_result
    if isinstance(warnings_result, BaseException):
        raise warnings_result

    return {
        "main": main_result,
        "community_reviews": reviews_result,
        "content_warnings": warnings_result,
    }
