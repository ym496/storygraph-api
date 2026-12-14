"""Domain exceptions mapped to HTTP error responses."""


class StoryGraphAPIError(Exception):
    """Base exception for all StoryGraph API errors."""

    status_code: int = 500
    error_code: str = "internal_error"

    def __init__(self, message: str = "An unexpected error occurred.") -> None:
        self.message = message
        super().__init__(message)


class BookNotFoundError(StoryGraphAPIError):
    """Raised when a requested book cannot be found on StoryGraph."""

    status_code = 404
    error_code = "book_not_found"


class UserNotFoundError(StoryGraphAPIError):
    """Raised when a requested user profile cannot be found on StoryGraph."""

    status_code = 404
    error_code = "user_not_found"


class PrivateProfileError(StoryGraphAPIError):
    """Raised when a user's reading list is private and no valid cookie was supplied."""

    status_code = 403
    error_code = "private_profile"


class UpstreamError(StoryGraphAPIError):
    """Raised when StoryGraph is unreachable, rate-limiting, or blocks requests."""

    status_code = 502
    error_code = "upstream_error"


class ParseError(StoryGraphAPIError):
    """Raised when StoryGraph HTML cannot be parsed into the expected structure."""

    status_code = 502
    error_code = "parse_error"
