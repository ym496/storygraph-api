# StoryGraph API (Unofficial)

An **unofficial** REST API for fetching book metadata and user reading lists from [The StoryGraph](https://app.thestorygraph.com/).

Live Base URL: **`https://storygraphapi.tech`** (Interactive API Reference at [`/docs`](https://storygraphapi.tech/docs))

## Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/v1/books/{book_id}` | Fetch book details, rating, tags, short & long descriptions, and content warnings |
| `GET` | `/v1/search?q={query}&page=1` | Search the StoryGraph catalog *(supports `X-Storygraph-Cookie`)* |
| `GET` | `/v1/users/{username}/currently-reading?page=1` | Fetch a user's currently-reading shelf *(supports `X-Storygraph-Cookie`)* |
| `GET` | `/v1/users/{username}/to-read?page=1` | Fetch a user's to-read shelf *(supports `X-Storygraph-Cookie`)* |
| `GET` | `/v1/users/{username}/books-read?page=1` | Fetch a user's books-read shelf *(supports `X-Storygraph-Cookie`)* |

## Authentication (`X-Storygraph-Cookie`)

Public book lookups work without any authentication.

Passing your StoryGraph `remember_user_token` cookie via the `X-Storygraph-Cookie` request header is recommended when:
* Accessing private user reading shelves.
* A search or user-list request encounters an upstream HTTP `502` or `403` response.

Authenticated user-shelf responses are isolated per token and return `Cache-Control: private, max-age=300`, so they are never shared with other users. Search results remain publicly cached because they represent catalog data rather than user data.

## Rate Limiting & Caching

* **Rate limit:** 30 requests per minute per IP (`429 Too Many Requests` with `Retry-After`).
* **Server caching:**
  * Book details: **7 days** (`604800s`, public)
  * Search results: **24 hours** (`86400s`, public)
  * User reading shelves: **5 minutes** (`300s`, public when unauthenticated, private per token when authenticated)
* Every response includes `meta.cached` and standard `Cache-Control` headers.


## Legacy Python Package

Before becoming a REST API, this repository hosted the `storygraph-api` Python package (`v0.2.1`), available on [PyPI (`storygraph-api`)](https://pypi.org/project/storygraph-api/). That package is now archived and no longer maintained; its source code and original documentation are preserved in [`./legacy`](./legacy) (see [`legacy/README.md`](./legacy/README.md)).

## Local Development

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Run tests:
```bash
pytest -v
```


## Contributing

Bug reports, suggestions, and pull requests are welcome! Open an issue on [GitHub](https://github.com/ym496/storygraph-api/issues) to discuss changes.

## License

This project is licensed under the [MIT License](./LICENSE).

## Disclaimer

This project is **unofficial** and is not affiliated with, endorsed by, or connected to The StoryGraph.
