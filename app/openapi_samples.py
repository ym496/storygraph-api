"""OpenAPI x-codeSamples generator for Redoc."""

from app.config import settings


def build_code_samples(
    path: str,
    *,
    headers: dict[str, str] | None = None,
) -> dict[str, list[dict[str, str]]]:
    """Build cURL, Python, and JavaScript request snippets."""
    base_url = settings.api_base_url.rstrip("/")
    url = f"{base_url}{path}"

    if headers:
        curl_headers = " ".join(f'-H "{k}: {v}"' for k, v in headers.items())
        curl_src = f'curl -X GET "{url}" \\\n  {curl_headers}'
        py_src = (
            "import httpx\n\n"
            "response = httpx.get(\n"
            f'    "{url}",\n'
            f"    headers={headers!r},\n"
            ")\n"
            "print(response.json())"
        )
        js_headers = ", ".join(f'"{k}": "{v}"' for k, v in headers.items())
        js_src = (
            f'const response = await fetch("{url}", {{\n'
            f"  headers: {{ {js_headers} }},\n"
            "});\n"
            "const data = await response.json();\n"
            "console.log(data);"
        )
    else:
        curl_src = f'curl -X GET "{url}"'
        py_src = (
            "import httpx\n\n"
            f'response = httpx.get("{url}")\n'
            "print(response.json())"
        )
        js_src = (
            f'const response = await fetch("{url}");\n'
            "const data = await response.json();\n"
            "console.log(data);"
        )

    return {
        "x-codeSamples": [
            {"lang": "Shell", "label": "cURL", "source": curl_src},
            {"lang": "Python", "label": "Python", "source": py_src},
            {"lang": "JavaScript", "label": "JavaScript", "source": js_src},
        ]
    }
