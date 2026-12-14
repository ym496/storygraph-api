"""HTML parser for StoryGraph book pages."""

import re
from bs4 import BeautifulSoup, Tag

from app.exceptions import (
    BookNotFoundError,
    ParseError,
    PrivateProfileError,
    UserNotFoundError,
)
from app.schemas.book import (
    BookData,
    BookDescription,
    BookSummary,
    BookWarnings,
    Pagination,
)

_PAGES_RE = re.compile(r"(\d+)\s+pages?\b")
_FIRST_PUB_RE = re.compile(r"first pub\s+([0-9]{4}|[^\s•]+)")
_DESC_SCRIPT_RE = re.compile(
    r'Description<\\?/h4><div class="trix-content mt-3">(.*?)<\\?/div>\'\s*\)',
    re.DOTALL,
)
_WARNING_COUNT_RE = re.compile(r"^(.*?)\s*\(\d+\)$")

_SEVERITY_MAP = {
    "Graphic": "graphic",
    "Moderate": "moderate",
    "Minor": "minor",
}


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    return list(dict.fromkeys(item for item in items if item))


def _is_not_found_page(soup: BeautifulSoup) -> bool:
    title_text = soup.title.get_text(strip=True) if soup.title else ""
    if "Book Not Found" in title_text:
        return True
    body_text = soup.body.get_text(" ", strip=True) if soup.body else ""
    return "Sorry, that book doesn't exist!" in body_text


def _parse_title_and_authors(soup: BeautifulSoup) -> tuple[str, list[str]]:
    title_block = soup.select_one(".book-title-author-and-series")
    if title_block is None:
        raise ParseError("Could not locate book title block in StoryGraph HTML.")

    h3_tag = title_block.find("h3")
    if h3_tag is None:
        raise ParseError("Could not locate book title heading in StoryGraph HTML.")

    title = h3_tag.get_text(" ", strip=True)
    if not title:
        raise ParseError("Book title heading was empty.")

    authors = _dedupe_preserve_order(
        [a.get_text(strip=True) for a in title_block.select("a[href^='/authors']")]
    )
    return title, authors


def _parse_edition_meta(soup: BeautifulSoup) -> tuple[int | None, str | None]:
    meta_p = soup.select_one("p span.toggle-edition-info-link")
    container: Tag | None = meta_p.parent if meta_p else None
    if container is None:
        container = soup.find(
            "p", class_="text-sm font-light text-darkestGrey dark:text-grey mt-1"
        )
    if container is None:
        return None, None

    text = container.get_text(" ", strip=True)
    pages_match = _PAGES_RE.search(text)
    pages = int(pages_match.group(1)) if pages_match else None

    pub_match = _FIRST_PUB_RE.search(text)
    first_pub = pub_match.group(1) if pub_match else None
    return pages, first_pub


def _parse_tags(soup: BeautifulSoup) -> list[str]:
    tag_section = soup.select_one("div.book-page-tag-section")
    if tag_section is None:
        return []
    return _dedupe_preserve_order(
        [span.get_text(strip=True) for span in tag_section.find_all("span")]
    )


def _parse_cover_url(soup: BeautifulSoup) -> str | None:
    cover_img = soup.select_one(".book-cover img")
    if cover_img is None:
        return None
    src = cover_img.get("src")
    return str(src) if src else None


def _normalize_whitespace(text: str) -> str:
    lines = [
        re.sub(r"[ \t]+", " ", line.replace("\xa0", " ")).strip()
        for line in text.splitlines()
    ]
    return "\n".join(line for line in lines if line)


def _clean_html_fragment(raw_html: str) -> str:
    fragment = BeautifulSoup(raw_html, "html.parser")
    # Preserve paragraph breaks from block <div>/<p>/<br> without splitting inline <strong>/<em>.
    blocks = fragment.find_all(["div", "p"], recursive=False)
    if blocks:
        parts = [_normalize_whitespace(block.get_text(" ", strip=False)) for block in blocks]
        return "\n".join(part for part in parts if part)
    return _normalize_whitespace(fragment.get_text(" ", strip=False))


def _clean_js_escaped_html(raw_html: str) -> str:
    unescaped = (
        raw_html.replace(r"\/", "/")
        .replace(r"\'", "'")
        .replace(r'\"', '"')
        .replace(r"\n", "\n")
    )
    return _clean_html_fragment(unescaped)


def _parse_description(soup: BeautifulSoup) -> BookDescription:
    trix_div = soup.select_one(".trix-content")
    short_desc: str | None = None
    if trix_div is not None:
        short_desc = _normalize_whitespace(trix_div.get_text(" ", strip=False)) or None

    long_desc: str | None = None
    for script in soup.find_all("script"):
        script_text = script.string or script.text or ""
        if "trix-content" not in script_text:
            continue
        match = _DESC_SCRIPT_RE.search(script_text)
        if match:
            cleaned = _clean_js_escaped_html(match.group(1))
            if cleaned:
                long_desc = cleaned
                break

    if long_desc is None:
        long_desc = short_desc

    return BookDescription(short=short_desc, long=long_desc)


def _parse_average_rating(reviews_html: str) -> float | None:
    reviews_soup = BeautifulSoup(reviews_html, "html.parser")
    rating_tag = reviews_soup.select_one("span.average-star-rating")
    if rating_tag is None:
        return None
    raw = rating_tag.get_text(strip=True)
    try:
        return float(raw)
    except ValueError:
        return None


def _parse_warnings(warnings_html: str) -> BookWarnings:
    warnings_soup = BeautifulSoup(warnings_html, "html.parser")
    panes = warnings_soup.select("div.standard-pane")
    if not panes:
        return BookWarnings()

    # Prefer the community/user-submitted warnings pane (second pane) or any pane with severity headings.
    target_pane: Tag | None = panes[1] if len(panes) > 1 else panes[0]
    grouped: dict[str, list[str]] = {"graphic": [], "moderate": [], "minor": []}
    current_bucket = "graphic"

    for child in target_pane.children:
        if not isinstance(child, Tag):
            continue
        if child.name == "p":
            heading = child.get_text(strip=True)
            if heading in _SEVERITY_MAP:
                current_bucket = _SEVERITY_MAP[heading]
        elif child.name == "div":
            raw_text = child.get_text(" ", strip=True)
            if not raw_text:
                continue
            match = _WARNING_COUNT_RE.match(raw_text)
            label = match.group(1).strip() if match else raw_text
            if label:
                grouped[current_bucket].append(label)

    return BookWarnings(**grouped)


def parse_book_pages(book_id: str, pages: dict[str, str]) -> BookData:
    """Parse fetched StoryGraph book HTML pages into a structured BookData model."""
    main_soup = BeautifulSoup(pages["main"], "html.parser")
    if _is_not_found_page(main_soup):
        raise BookNotFoundError(f"Book '{book_id}' was not found.")

    title, authors = _parse_title_and_authors(main_soup)
    page_count, first_pub = _parse_edition_meta(main_soup)
    tags = _parse_tags(main_soup)
    cover_url = _parse_cover_url(main_soup)
    description = _parse_description(main_soup)
    average_rating = _parse_average_rating(pages["community_reviews"])
    warnings = _parse_warnings(pages["content_warnings"])

    return BookData(
        book_id=book_id,
        title=title,
        authors=authors,
        pages=page_count,
        first_pub=first_pub,
        tags=tags,
        average_rating=average_rating,
        description=description,
        cover_url=cover_url,
        warnings=warnings,
    )


def _extract_edition_field(edition_div: Tag | None, label: str) -> str | None:
    if edition_div is None:
        return None
    for p_tag in edition_div.find_all("p"):
        text = p_tag.get_text(" ", strip=True)
        if text.startswith(label):
            value = text[len(label) :].strip()
            return value or None
    return None


def _parse_book_card(card: Tag) -> BookSummary | None:
    book_id = str(card.get("data-book-id") or "").strip()
    if not book_id:
        return None

    title_block = card.select_one(".book-title-author-and-series")
    if title_block is None:
        return None
    title_link = title_block.select_one("h3 a")
    if title_link is None:
        return None
    title = title_link.get_text(" ", strip=True)
    if not title:
        return None

    authors = _dedupe_preserve_order(
        [a.get_text(strip=True) for a in title_block.select("a[href^='/authors']")]
    )

    pages: int | None = None
    edition_link = card.select_one(".toggle-edition-info-link")
    if edition_link is not None:
        pages_match = _PAGES_RE.search(edition_link.get_text(" ", strip=True))
        if pages_match:
            pages = int(pages_match.group(1))

    edition_div = card.select_one(".edition-info")
    isbn = _extract_edition_field(edition_div, "ISBN/UID:")
    language = _extract_edition_field(edition_div, "Language:")
    first_pub = _extract_edition_field(edition_div, "Original Pub Year:")

    tag_box = card.select_one(r"div.hidden.md\:block.md\:mt-2")
    tags = (
        _dedupe_preserve_order(
            [span.get_text(strip=True) for span in tag_box.find_all("span", recursive=False)]
        )
        if tag_box is not None
        else []
    )

    return BookSummary(
        book_id=book_id,
        title=title,
        authors=authors,
        pages=pages,
        first_pub=first_pub,
        isbn=isbn,
        language=language,
        tags=tags,
        cover_url=_parse_cover_url(card),
    )


def parse_book_list(
    html: str, page: int = 1
) -> tuple[list[BookSummary], Pagination]:
    """Parse StoryGraph book cards and pagination from any list HTML page."""
    soup = BeautifulSoup(html, "html.parser")
    items: list[BookSummary] = []
    seen_ids: set[str] = set()

    for card in soup.select("div.book-pane[data-book-id]"):
        item = _parse_book_card(card)
        if item is None or item.book_id in seen_ids:
            continue
        seen_ids.add(item.book_id)
        items.append(item)

    has_next_page = soup.select_one(f"a[href*='page={page + 1}']") is not None
    pagination = Pagination(
        page=page,
        count=len(items),
        has_next_page=has_next_page,
    )
    return items, pagination


def parse_user_list_results(
    html: str, username: str, page: int = 1
) -> tuple[list[BookSummary], Pagination]:
    """Parse a StoryGraph user reading list page, surfacing private/not-found errors."""
    soup = BeautifulSoup(html, "html.parser")
    title_text = soup.title.get_text(strip=True) if soup.title else ""
    body_text = soup.body.get_text(" ", strip=True) if soup.body else ""

    if "Not Found | The StoryGraph" in title_text or "Sorry, that page doesn't exist" in body_text:
        raise UserNotFoundError(f"User '{username}' was not found on StoryGraph.")

    if "profile is private" in body_text:
        raise PrivateProfileError(
            f"Profile '{username}' is private. Pass a valid X-Storygraph-Cookie header if you have access."
        )

    return parse_book_list(html, page=page)
