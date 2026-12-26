"""Interpret the three YIFY page layouts using site2md's HTML interface."""

from __future__ import annotations

import base64
import re

from site2md.html import HtmlPage

from . import config
from .custom_types import Movie
from .exceptions import YifyError


def extract_movies(page: HtmlPage) -> list[Movie]:
    """Read each movie listing with its own IMDb link, year and score.

    Args:
        page: YIFY search results.

    Returns:
        list[Movie]: Distinct movies sorted by score and year, with unrated movies last.

    Raises:
        YifyError: If the page is neither a list of movies nor a recognizable empty search.
    """
    movies: dict[str, Movie] = {}
    cards = page.soup.select("li.media-movie-clickable")
    for card in cards:
        link, url = next(page.links("div.media-body > a[href]", within=card), (None, None))
        if link is None or url is None:
            continue
        path = url.removeprefix(config.ROOT_URL)
        match = re.fullmatch(r"/movie-imdb/(tt[0-9]+)/?", path)
        if not match:
            continue
        title = page.text("h3.media-heading", within=link) or ""
        # A movie title from the site is printed directly in the terminal.
        title = "".join(char for char in title if char.isprintable())
        year = ""
        score = None
        for info in link.select("span.movinfo-section"):
            text = info.get_text(strip=True)
            if "year" in text.lower():
                year = re.sub("year", "", text, flags=re.IGNORECASE).strip()
            elif "imdb" in text.lower():
                rating = re.search(r"\d+(?:\.\d+)?", text)
                if rating:
                    score = float(rating[0])
        if title and re.fullmatch("[0-9]{4}", year):
            imdb_id = match[1]
            movies.setdefault(imdb_id, Movie(title, int(year), score, imdb_id))

    if not movies:
        page_title = page.text("title") or ""
        if not cards and "subtitles search results" in page_title.lower():
            return []
        raise YifyError("Unexpected movie search page. The site layout may have changed.")
    return sorted(
        movies.values(),
        key=lambda m: (m.score if m.score is not None else -1, m.year),
        reverse=True,
    )


def extract_releases(page: HtmlPage) -> dict[str, list[str | None]]:
    """Group distinct release links by language without changing their order.

    Args:
        page: The selected movie's subtitle table.

    Returns:
        dict[str, list[str | None]]: Release URLs by lowercase language name.
            Missing links retain their position so a later release cannot replace them.

    Raises:
        YifyError: If the page has no recognizable subtitle rows.
    """
    releases: dict[str, list[str | None]] = {}
    seen: set[tuple[str, str]] = set()
    for row in page.soup.select("tr[data-id]"):
        label = row.select_one("span.sub-lang")
        if label is None:
            continue
        # Ignore padding around inline fragments of a single language name.
        language = label.get_text(strip=True).lower()
        url = page.first_url(within=row, matching=config.RELEASE_URL)
        if url is not None:
            if (language, url) in seen:
                continue
            seen.add((language, url))
        releases.setdefault(language, []).append(url)

    if not releases:
        raise YifyError("Unexpected movie page. Could not find the subtitle table.")
    return releases


def extract_archive_url(page: HtmlPage) -> str:
    """Decode and validate the download button for a single release.

    Args:
        page: The release detail page.

    Returns:
        str: An HTTPS ZIP URL on an allowed YIFY host.

    Raises:
        YifyError: If the button is missing or the encoded or legacy link is invalid.
    """
    button = page.soup.select_one("a#btn-download-subtitle, a.btn-icon.download-subtitle")
    if button is None:
        raise YifyError("Missing subtitle download button.")
    encoded = button.get("data-link")
    url = button.get("href")
    if isinstance(encoded, str):
        try:
            url = base64.b64decode(encoded.strip(), validate=True).decode("utf-8")
        except ValueError as exc:
            raise YifyError("Invalid encoded subtitle link.") from exc

    if not isinstance(url, str) or not re.fullmatch(
        r"https://(?:subtitles|www)\.yts-subs\.com/[^?#\s\\]+\.zip(?:\?[^#\s\\]*)?", url
    ):
        raise YifyError("Invalid subtitle archive URL.")
    return url
