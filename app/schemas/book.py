"""Response models for book endpoints."""

from pydantic import BaseModel, Field


class BookWarnings(BaseModel):
    """Content warnings grouped by severity."""

    graphic: list[str] = Field(default_factory=list, examples=[["Death", "Murder"]])
    moderate: list[str] = Field(
        default_factory=list, examples=[["Grief", "Suicidal thoughts"]]
    )
    minor: list[str] = Field(default_factory=list, examples=[["Blood"]])


class BookDescription(BaseModel):
    """Short (preview) and long (full) book descriptions."""

    short: str | None = Field(
        default=None,
        examples=["For the bicentennial of its first publication..."],
    )
    long: str | None = Field(
        default=None,
        examples=[
            "For the bicentennial of its first publication, Mary Shelley's original 1818 text..."
        ],
    )


class BookData(BaseModel):
    """Structured metadata for a single StoryGraph book."""

    book_id: str = Field(examples=["c9f2f56a-ec66-416f-9b4e-1dce00540e22"])
    title: str = Field(examples=["Frankenstein: The 1818 Text"])
    authors: list[str] = Field(
        default_factory=list, examples=[["Mary Shelley", "Charlotte Gordon"]]
    )
    pages: int | None = Field(default=None, examples=[280])
    first_pub: str | None = Field(default=None, examples=["1818"])
    tags: list[str] = Field(
        default_factory=list,
        examples=[["fiction", "classics", "horror", "dark", "reflective"]],
    )
    average_rating: float | None = Field(default=None, examples=[3.91])
    description: BookDescription = Field(default_factory=BookDescription)
    cover_url: str | None = Field(
        default=None,
        examples=["https://cdn.thestorygraph.com/s4vjlsi9gwb1ksolaangh0jwpd4p"],
    )
    warnings: BookWarnings = Field(default_factory=BookWarnings)


class ResponseMeta(BaseModel):
    """Metadata attached to API responses."""

    cached: bool = False


class BookDetailResponse(BaseModel):
    """Top-level response envelope for GET /v1/books/{book_id}."""

    data: BookData
    meta: ResponseMeta = Field(default_factory=ResponseMeta)


class BookSummary(BaseModel):
    """Summary book record returned by search results and user reading lists."""

    book_id: str = Field(examples=["c9f2f56a-ec66-416f-9b4e-1dce00540e22"])
    title: str = Field(examples=["Frankenstein: The 1818 Text"])
    authors: list[str] = Field(default_factory=list, examples=[["Mary Shelley"]])
    pages: int | None = Field(default=None, examples=[280])
    first_pub: str | None = Field(default=None, examples=["1818"])
    isbn: str | None = Field(default=None, examples=["9780143131847"])
    language: str | None = Field(default=None, examples=["English"])
    tags: list[str] = Field(
        default_factory=list, examples=[["fiction", "classics", "horror", "dark"]]
    )
    cover_url: str | None = Field(
        default=None,
        examples=["https://cdn.thestorygraph.com/s4vjlsi9gwb1ksolaangh0jwpd4p"],
    )


class Pagination(BaseModel):
    """Pagination details for list responses."""

    page: int = Field(examples=[1])
    count: int = Field(examples=[10])
    has_next_page: bool = Field(default=False, examples=[True])


class SearchResponse(BaseModel):
    """Top-level response envelope for GET /v1/search."""

    query: str = Field(examples=["frankenstein"])
    data: list[BookSummary] = Field(default_factory=list)
    pagination: Pagination
    meta: ResponseMeta = Field(default_factory=ResponseMeta)


class UserBooksResponse(BaseModel):
    """Top-level response envelope for user reading list endpoints."""

    username: str = Field(examples=["nadia"])
    shelf: str = Field(examples=["books-read"])
    data: list[BookSummary] = Field(default_factory=list)
    pagination: Pagination
    meta: ResponseMeta = Field(default_factory=ResponseMeta)


class ErrorDetail(BaseModel):
    """Structured error payload."""

    code: str = Field(examples=["book_not_found"])
    message: str = Field(examples=["Book 'invalid-id' was not found."])


class ErrorResponse(BaseModel):
    """Top-level error response envelope."""

    error: ErrorDetail
