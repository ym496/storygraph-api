"""FastAPI entrypoint for the StoryGraph REST API."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.config import settings
from app.exceptions import StoryGraphAPIError
from app.routers import books, search, users
from app.services.http_client import close_http_client, init_http_client
from app.services.rate_limiter import RateLimitMiddleware

OPENAPI_DESCRIPTION = """
An **unofficial** REST API for fetching book metadata and reading data from [The StoryGraph](https://app.thestorygraph.com/).

# Information

## Rate Limiting

| Window | Requests |
| --- | --- |
| Per Minute | 30 requests per IP |

Rate-limit status headers (`X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `Retry-After` on `429`) are returned on every API response.

## Authentication

Public book lookups work without authentication.

Pass your StoryGraph `remember_user_token` cookie in the **`X-Storygraph-Cookie`** request header when:
* Accessing private user reading shelves.
* An upstream `502` / `403` error occurs on search or user-list requests.

User-shelf requests with `X-Storygraph-Cookie` are cached privately per token (`Cache-Control: private`) and never shared with other callers.

## Caching

Responses from StoryGraph are cached temporarily to keep response times fast and reduce upstream load:

| Resource | Default TTL | Scope |
| --- | --- | --- |
| Book details | 7 days (`604800s`) | Public |
| Search results | 24 hours (`86400s`) | Public |
| Public user lists | 5 minutes (`300s`) | Public |
| Authenticated user lists | 5 minutes (`300s`) | Private (per token) |

Every response includes `meta.cached` (`true`/`false`) and standard `Cache-Control` headers.

## Allowed HTTP(s) requests

Only **`GET`** requests are supported for read-only data retrieval. Write or account-mutation operations are not supported.

## HTTP Responses

| Status | Meaning |
| --- | --- |
| `200` | Request succeeded |
| `403` | Private profile or authentication required |
| `404` | Book or user not found |
| `422` | Invalid query or path parameters |
| `429` | Rate limit exceeded (`30 requests/minute`) |
| `502` | Upstream StoryGraph error or challenge block |

## JSON Error Response

All API errors return a consistent JSON structure:

```json
{
  "error": {
    "code": "book_not_found",
    "message": "Book 'example-id' was not found."
  }
}
```

## Disclaimer

This project is **unofficial** and is not affiliated with, endorsed by, or connected to The StoryGraph.
""".strip()

OPENAPI_TAGS = [
    {"name": "books"},
    {"name": "users"},
]


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage shared HTTP connection pool across application lifecycle."""
    await init_http_client()
    try:
        yield
    finally:
        await close_http_client()


_base_url = settings.api_base_url.rstrip("/")

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=OPENAPI_DESCRIPTION,
    openapi_tags=OPENAPI_TAGS,
    servers=[
        {"url": _base_url, "description": "Production"},
    ],
    contact={
        "name": "GitHub Repository",
        "url": "https://github.com/ym496/storygraph-api",
    },
    license_info={
        "name": "MIT",
        "url": "https://github.com/ym496/storygraph-api/blob/main/LICENSE",
    },
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.exception_handler(StoryGraphAPIError)
async def storygraph_error_handler(
    _request: Request, exc: StoryGraphAPIError
) -> JSONResponse:
    """Convert domain exceptions into JSON error responses."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.error_code, "message": exc.message}},
    )


@app.get("/", include_in_schema=False)
async def redirect_root_to_docs() -> RedirectResponse:
    """Redirect base URL visitors to the API documentation."""
    return RedirectResponse(url="/docs")


@app.get("/docs", include_in_schema=False)
async def redoc_docs() -> HTMLResponse:
    """Render Redoc v3 API documentation."""
    html = f"""<!DOCTYPE html>
<html>
  <head>
    <title>{settings.app_name} - Docs</title>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <style>
      html,
      body {{
        margin: 0;
        padding: 0;
        overscroll-behavior: none;
      }}
      #redoc-container {{
        overscroll-behavior: none;
      }}
      #redoc-container pre {{
        padding-bottom: 22px !important;
      }}
      #redoc-container h1 {{
        font-weight: 700 !important;
      }}
      #redoc-container h2 {{
        font-weight: 600 !important;
      }}
      #redoc-container nav > ul > li > a,
      #redoc-container nav > ul > li > button,
      #redoc-container [role="tree"] > li > a,
      #redoc-container [role="tree"] > li > div > a,
      #redoc-container [role="tree"] > li > div > button {{
        font-weight: 700 !important;
      }}
      /* Hide copy and heading anchor buttons across titles, endpoints, and code blocks */
      #redoc-container button[aria-label*="copy" i],
      #redoc-container button[title*="copy" i],
      #redoc-container a[aria-label*="copy" i],
      #redoc-container [data-testid*="copy" i],
      #redoc-container [class*="copy" i]:is(button, a, span),
      #redoc-container h1 a[href^="#"],
      #redoc-container h2 a[href^="#"],
      #redoc-container h3 a[href^="#"],
      #redoc-container a[href^="#"] svg {{
        display: none !important;
      }}
    </style>
  </head>
  <body>
    <div id="redoc-container"></div>
    <script type="module">
      import {{ init }} from "https://cdn.redoc.ly/redoc/v3.x/bundles/redoc.standalone.js";
      const spec = await fetch("/openapi.json").then((r) => r.json());
      if (spec.info) {{
        spec.info.version = "";
      }}
      init(
        spec,
        {{
          hideDownloadButtons: true,
          navigation: {{ actions: {{ hide: true }} }},
        }},
        document.getElementById("redoc-container"),
      );
    </script>
  </body>
</html>"""
    return HTMLResponse(content=html)


@app.get("/redoc", include_in_schema=False)
async def redirect_redoc_to_docs() -> RedirectResponse:
    """Redirect /redoc to /docs."""
    return RedirectResponse(url="/docs")


@app.get("/swagger", include_in_schema=False)
async def swagger_docs() -> HTMLResponse:
    """Interactive Swagger UI console."""
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title=f"{settings.app_name} - Swagger UI",
    )


app.include_router(books.router, prefix="/v1")
app.include_router(search.router, prefix="/v1")
app.include_router(users.router, prefix="/v1")
