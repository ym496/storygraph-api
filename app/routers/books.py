"""Book endpoints for fetching StoryGraph book metadata."""

from fastapi import APIRouter, Path, Response

from app.config import settings
from app.openapi_samples import build_code_samples
from app.schemas.book import BookDetailResponse, ErrorResponse, ResponseMeta
from app.services.books_parser import parse_book_pages
from app.services.books_scraper import fetch_book_pages
from app.services.cache import cache, cache_control_header

router = APIRouter(prefix="/books", tags=["books"])


@router.get(
    "/{book_id}",
    summary="getBookById",
    operation_id="getBookById",
    response_model=BookDetailResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Book not found on StoryGraph"},
        502: {"model": ErrorResponse, "description": "StoryGraph upstream error"},
    },
    openapi_extra=build_code_samples(
        "/v1/books/c9f2f56a-ec66-416f-9b4e-1dce00540e22"
    ),
)
async def get_book(
    response: Response,
    book_id: str = Path(
        ...,
        description="StoryGraph book UUID",
        examples=["c9f2f56a-ec66-416f-9b4e-1dce00540e22"],
    ),
) -> BookDetailResponse:
    """Fetch book metadata, average rating, tags, and content warnings by book ID."""
    cache_key = f"book:v1:{book_id}"
    response.headers["Cache-Control"] = cache_control_header(
        settings.book_cache_ttl_seconds, enabled=settings.cache_enabled
    )

    if settings.cache_enabled:
        cached_book = cache.get(cache_key)
        if cached_book is not None:
            return BookDetailResponse(data=cached_book, meta=ResponseMeta(cached=True))

    pages = await fetch_book_pages(book_id)
    book = parse_book_pages(book_id, pages)

    if settings.cache_enabled:
        cache.set(cache_key, book, settings.book_cache_ttl_seconds)

    return BookDetailResponse(data=book, meta=ResponseMeta(cached=False))
