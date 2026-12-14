"""HTTP client wrapper with shared connection pooling for StoryGraph."""

import httpx

from app.config import settings
from app.exceptions import BookNotFoundError, PrivateProfileError, UpstreamError

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

_shared_client: httpx.AsyncClient | None = None


def _build_async_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        headers=DEFAULT_HEADERS,
        timeout=settings.request_timeout_seconds,
        follow_redirects=True,
        limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
    )


async def init_http_client() -> httpx.AsyncClient:
    """Initialize the shared AsyncClient connection pool on app startup."""
    global _shared_client
    if _shared_client is None or _shared_client.is_closed:
        _shared_client = _build_async_client()
    return _shared_client


async def close_http_client() -> None:
    """Close the shared AsyncClient connection pool on app shutdown."""
    global _shared_client
    if _shared_client is not None and not _shared_client.is_closed:
        await _shared_client.aclose()
    _shared_client = None


def get_http_client() -> httpx.AsyncClient | None:
    """Return the active shared client if initialized, else None."""
    if _shared_client is not None and not _shared_client.is_closed:
        return _shared_client
    return None


def build_auth_cookies(cookie: str | None) -> dict[str, str] | None:
    """Build a StoryGraph cookie dict from a raw remember_user_token string."""
    if not cookie:
        return None
    clean = cookie.strip()
    return {"remember_user_token": clean} if clean else None


async def fetch_html(url: str, cookies: dict[str, str] | None = None) -> str:
    """Fetch raw HTML from a StoryGraph URL using the shared connection pool."""
    try:
        if _shared_client is not None and not _shared_client.is_closed:
            response = await _shared_client.get(url, cookies=cookies)
        else:
            async with _build_async_client() as client:
                response = await client.get(url, cookies=cookies)
    except httpx.RequestError as exc:
        raise UpstreamError(f"Failed to reach StoryGraph: {exc}") from exc

    if response.status_code == 404:
        raise BookNotFoundError(f"Resource not found at {url}")
    if "/users/sign_in" in str(response.url):
        raise PrivateProfileError(
            "Authentication required. Pass a valid X-Storygraph-Cookie header."
        )
    if (
        response.status_code == 403
        and response.headers.get("cf-mitigated") == "challenge"
    ):
        raise UpstreamError(
            "Upstream blocked the request with a verification challenge (HTTP 403)."
        )
    if response.status_code >= 400:
        raise UpstreamError(
            f"StoryGraph returned HTTP {response.status_code} for {url}"
        )

    return response.text
