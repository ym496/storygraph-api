"""User reading list endpoints (currently-reading, to-read, books-read)."""

import hashlib

from fastapi import APIRouter, Header, HTTPException, Path, Query, Response

from app.config import settings
from app.openapi_samples import build_code_samples
from app.schemas.book import ErrorResponse, ResponseMeta, UserBooksResponse
from app.services.books_parser import parse_user_list_results
from app.services.cache import cache, cache_control_header
from app.services.users_scraper import fetch_user_list_page

router = APIRouter(prefix="/users", tags=["users"])

_ERROR_RESPONSES = {
    403: {"model": ErrorResponse, "description": "Private profile or invalid cookie"},
    404: {"model": ErrorResponse, "description": "User not found"},
    502: {"model": ErrorResponse, "description": "StoryGraph upstream or challenge error"},
}


async def _fetch_user_shelf(
    username: str,
    shelf: str,
    page: int,
    cookie: str | None,
    response: Response,
) -> UserBooksResponse:
    clean_username = username.strip()
    if not clean_username:
        raise HTTPException(status_code=422, detail="Username cannot be blank.")

    clean_cookie = cookie.strip() if cookie else None
    is_authenticated = clean_cookie is not None
    use_cache = settings.cache_enabled
    response.headers["Cache-Control"] = cache_control_header(
        settings.user_cache_ttl_seconds,
        enabled=use_cache,
        private=is_authenticated,
    )

    # Scope authenticated user-shelf caches by hashed token so private shelves never leak across callers.
    scope = (
        hashlib.sha256(clean_cookie.encode()).hexdigest()[:16]
        if clean_cookie is not None
        else "public"
    )
    cache_key = f"user:v1:{scope}:{clean_username.lower()}:{shelf}:p{page}"
    if use_cache:
        cached = cache.get(cache_key)
        if cached is not None:
            items, pagination = cached
            return UserBooksResponse(
                username=clean_username,
                shelf=shelf,
                data=items,
                pagination=pagination,
                meta=ResponseMeta(cached=True),
            )

    html = await fetch_user_list_page(
        clean_username, shelf, page=page, cookie=clean_cookie
    )
    items, pagination = parse_user_list_results(html, clean_username, page=page)

    if use_cache:
        cache.set(cache_key, (items, pagination), settings.user_cache_ttl_seconds)

    return UserBooksResponse(
        username=clean_username,
        shelf=shelf,
        data=items,
        pagination=pagination,
        meta=ResponseMeta(cached=False),
    )


@router.get(
    "/{username}/currently-reading",
    summary="getUserCurrentlyReading",
    operation_id="getUserCurrentlyReading",
    response_model=UserBooksResponse,
    responses=_ERROR_RESPONSES,
    openapi_extra=build_code_samples(
        "/v1/users/nadia/currently-reading?page=1",
        headers={"X-Storygraph-Cookie": "<optional remember_user_token>"},
    ),
)
async def get_currently_reading(
    response: Response,
    username: str = Path(
        ..., description="StoryGraph username", examples=["nadia"]
    ),
    page: int = Query(1, ge=1, le=200, description="1-based page number"),
    x_storygraph_cookie: str | None = Header(
        default=None,
        alias="X-Storygraph-Cookie",
        description="Optional StoryGraph remember_user_token cookie for private profiles",
    ),
) -> UserBooksResponse:
    """Fetch a user's currently-reading list."""
    return await _fetch_user_shelf(
        username, "currently-reading", page, x_storygraph_cookie, response
    )


@router.get(
    "/{username}/to-read",
    summary="getUserToRead",
    operation_id="getUserToRead",
    response_model=UserBooksResponse,
    responses=_ERROR_RESPONSES,
    openapi_extra=build_code_samples(
        "/v1/users/nadia/to-read?page=1",
        headers={"X-Storygraph-Cookie": "<optional remember_user_token>"},
    ),
)
async def get_to_read(
    response: Response,
    username: str = Path(
        ..., description="StoryGraph username", examples=["nadia"]
    ),
    page: int = Query(1, ge=1, le=200, description="1-based page number"),
    x_storygraph_cookie: str | None = Header(
        default=None,
        alias="X-Storygraph-Cookie",
        description="Optional StoryGraph remember_user_token cookie for private profiles",
    ),
) -> UserBooksResponse:
    """Fetch a user's to-read list."""
    return await _fetch_user_shelf(
        username, "to-read", page, x_storygraph_cookie, response
    )


@router.get(
    "/{username}/books-read",
    summary="getUserBooksRead",
    operation_id="getUserBooksRead",
    response_model=UserBooksResponse,
    responses=_ERROR_RESPONSES,
    openapi_extra=build_code_samples(
        "/v1/users/nadia/books-read?page=1",
        headers={"X-Storygraph-Cookie": "<optional remember_user_token>"},
    ),
)
async def get_books_read(
    response: Response,
    username: str = Path(
        ..., description="StoryGraph username", examples=["nadia"]
    ),
    page: int = Query(1, ge=1, le=200, description="1-based page number"),
    x_storygraph_cookie: str | None = Header(
        default=None,
        alias="X-Storygraph-Cookie",
        description="Optional StoryGraph remember_user_token cookie for private profiles",
    ),
) -> UserBooksResponse:
    """Fetch a user's books-read list."""
    return await _fetch_user_shelf(
        username, "books-read", page, x_storygraph_cookie, response
    )
