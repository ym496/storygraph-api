# StoryGraph API

An unofficial REST API for fetching book and user reading data from [The StoryGraph](https://app.thestorygraph.com/), designed to be called directly over HTTP from any language or platform without installing a language-specific package.

> [!NOTE]
> **Project Transition Notice:** This repository previously hosted the `storygraph-api` Python package (`v0.2.1`). That package is now archived and no longer actively maintained—all original package code and documentation have been moved to the [`legacy/`](./legacy) directory (see [`legacy/README.md`](./legacy/README.md)).
>
> Development is now focused on building a standalone, public HTTP REST API (removing the old Selenium dependency in favor of lightweight HTTP scraping and caching).

## Status

**In Progress** — Currently migrating away from the legacy Python package and exploring non-Selenium scraping and REST API architecture.

### Planned Capabilities
- **Book Details**: Fetch metadata, ratings, descriptions, tags, and content warnings by book ID.
- **Book Search**: Search StoryGraph's catalog and receive structured JSON results.
- **User Lists**: Fetch reading lists (`currently-reading`, `to-read`, `books-read`) for public profiles using a user-supplied session token header.

## Legacy Python Package

If you are looking for the older `pip install storygraph-api` package, its source code and usage instructions are preserved in [`legacy/`](./legacy).

## Contributing

Bug reports, suggestions, and pull requests are welcome! Please open an issue on [GitHub](https://github.com/ym496/storygraph-api/issues) to discuss changes.

## License

This project is licensed under the [MIT License](./LICENSE).
