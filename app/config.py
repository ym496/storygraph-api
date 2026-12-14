"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the StoryGraph REST API."""

    app_name: str = os.getenv("APP_NAME", "StoryGraph API (Unofficial)")
    app_version: str = os.getenv("APP_VERSION", "0.1.0")
    api_base_url: str = os.getenv("API_BASE_URL", "https://storygraphapi.tech")
    storygraph_base_url: str = os.getenv(
        "STORYGRAPH_BASE_URL", "https://app.thestorygraph.com"
    )
    request_timeout_seconds: float = float(os.getenv("REQUEST_TIMEOUT_SECONDS", "15.0"))
    cache_enabled: bool = _env_bool("CACHE_ENABLED", True)
    cache_max_entries: int = int(os.getenv("CACHE_MAX_ENTRIES", "1000"))
    redis_url: str | None = os.getenv("REDIS_URL") or None
    book_cache_ttl_seconds: int = int(os.getenv("BOOK_CACHE_TTL_SECONDS", "604800"))
    search_cache_ttl_seconds: int = int(os.getenv("SEARCH_CACHE_TTL_SECONDS", "86400"))
    user_cache_ttl_seconds: int = int(os.getenv("USER_CACHE_TTL_SECONDS", "300"))
    rate_limit_enabled: bool = _env_bool("RATE_LIMIT_ENABLED", True)
    rate_limit_requests: int = int(os.getenv("RATE_LIMIT_REQUESTS", "30"))
    rate_limit_window_seconds: int = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))


settings = Settings()
