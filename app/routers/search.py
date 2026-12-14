"""Search endpoint for querying books on StoryGraph."""

from fastapi import APIRouter, Header, HTTPException, Query, Response

from app.config import settings
from app.openapi_samples import build_code_samples
from app.schemas.book import ErrorResponse, ResponseMeta, SearchResponse
from app.services.books_parser import parse_book_list
from app.services.books_scraper import fetch_search_page
from app.services.cache import cache, cache_control_header

router = APIRouter(prefix="/search", tags=["books"])


@router.get(
    "",
    summary="getBookSearch",
    operation_id="getBookSearch",
    response_model=SearchResponse,
    responses={
        403: {"model": ErrorResponse, "description": "Authentication required"},
        502: {"model": ErrorResponse, "description": "StoryGraph upstream or challenge error"},
    },
    openapi_extra=build_code_samples(
        "/v1/search?q=frankenstein&page=1",
        headers={"X-Storygraph-Cookie": "<remember_user_token>"},
    ),
)
async def search_books(
    response: Response,
    q: str = Query(
        ...,
        min_length=1,
        max_length=200,
        description="Book title, author, or ISBN",
        examples=["frankenstein"],
    ),
    page: int = Query(1, ge=1, le=50, description="1-based search results page"),
    x_storygraph_cookie: str | None = Header(
        default=None,
        alias="X-Storygraph-Cookie",
        description="Optional StoryGraph remember_user_token cookie",
    ),
) -> SearchResponse:
    """Search StoryGraph's catalog and return paginated book summaries."""
    normalized_query = q.strip()
    if not normalized_query:
        raise HTTPException(status_code=422, detail="Query parameter 'q' cannot be blank.")

    clean_cookie = x_storygraph_cookie.strip() if x_storygraph_cookie else None
    use_cache = settings.cache_enabled
    response.headers["Cache-Control"] = cache_control_header(
        settings.search_cache_ttl_seconds, enabled=use_cache
    )

    cache_key = f"search:v1:{normalized_query.lower()}:p{page}"
    if use_cache:
        cached = cache.get(cache_key)
        if cached is not None:
            items, pagination = cached
            return SearchResponse(
                query=normalized_query,
                data=items,
                pagination=pagination,
                meta=ResponseMeta(cached=True),
            )

    html = await fetch_search_page(normalized_query, page=page, cookie=clean_cookie)
    items, pagination = parse_book_list(html, page=page)

    if use_cache:
        cache.set(cache_key, (items, pagination), settings.search_cache_ttl_seconds)

    return SearchResponse(
        query=normalized_query,
        data=items,
        pagination=pagination,
        meta=ResponseMeta(cached=False),
    )
