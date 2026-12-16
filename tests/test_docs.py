"""Tests for documentation routes and OpenAPI specification."""

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

client = TestClient(app)


def test_root_redirects_to_docs() -> None:
    """GET / redirects to /docs."""
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/docs"


def test_health_endpoint_removed() -> None:
    """Redundant /v1/health endpoint is not exposed."""
    assert client.get("/v1/health").status_code == 404


def test_docs_endpoints_and_openapi_schema() -> None:
    """Redoc (/docs), /redoc redirect, Swagger (/swagger), and OpenAPI schema load cleanly."""
    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert "hideDownloadButtons: true" in docs_res.text
    assert 'spec.info.version = ""' in docs_res.text
    assert "overscroll-behavior: none" in docs_res.text
    assert "redoc/v3.x/bundles/redoc.standalone.js" in docs_res.text
    assert "padding-bottom" in docs_res.text

    redoc_res = client.get("/redoc", follow_redirects=False)
    assert redoc_res.status_code in (302, 307)
    assert redoc_res.headers["location"] == "/docs"

    assert client.get("/swagger").status_code == 200

    schema = client.get("/openapi.json").json()
    info = schema["info"]
    assert info["title"] == settings.app_name
    assert info["version"] == settings.app_version
    assert info["license"]["name"] == "MIT"
    assert schema["servers"][0]["url"] == settings.api_base_url.rstrip("/")
    assert info["description"].startswith("An **unofficial** REST API")
    assert "# Information" in info["description"]
    assert "## Rate Limiting" in info["description"]
    assert "## Disclaimer" in info["description"]

    assert "/" not in schema["paths"]
    assert "/v1/health" not in schema["paths"]
    book_op = schema["paths"]["/v1/books/{book_id}"]["get"]
    assert book_op["operationId"] == "getBookById"
    assert [s["label"] for s in book_op["x-codeSamples"]] == [
        "cURL",
        "Python",
        "JavaScript",
    ]
