"""Shared pytest fixtures for test isolation."""

import pytest

from app.services.rate_limiter import rate_limiter


@pytest.fixture(autouse=True)
def reset_rate_limiter() -> None:
    """Clear per-IP rate-limit buckets before every test."""
    rate_limiter.clear()
