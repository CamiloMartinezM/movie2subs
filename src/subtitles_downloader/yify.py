"""Search YIFY and fetch the archives for a movie's subtitle releases."""

from __future__ import annotations

import base64
import io
import re
import zipfile
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from . import config
from .custom_types import Language, Movie
from .exceptions import ArchiveError, YifyError


def search_movies(query: str) -> list[Movie]:
    """Find distinct movies in descending order of IMDb score, then year.

    Args:
        query: Title or part of a title to search for.

    Returns:
        list[Movie]: Movies in display order, with unrated movies last.

    Raises:
        YifyError: If the search fails or the results page is unrecognizable.
    """
    page = _page(f"{config.ROOT_URL}/search/{quote(query, safe='')}")
    movies: dict[str, Movie] = {}
    cards = page.select("li.media-movie-clickable")
    for card in cards:
        link = card.select_one("div.media-body > a[href]")
        if link is None:
            continue
        href = link.get("href")
        heading = link.select_one("h3.media-heading")
        if not isinstance(href, str) or heading is None:
            continue
        path = href.removeprefix(config.ROOT_URL)
        match = re.fullmatch(r"/movie-imdb/(tt[0-9]+)/?", path)
        if not match:
            continue
        title = " ".join(heading.get_text().split())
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
        if not cards and page.title and "subtitles search results" in page.title.get_text().lower():
            return []
        raise YifyError("Unexpected movie search page. The site layout may have changed.")
    return sorted(
        movies.values(),
        key=lambda m: (m.score if m.score is not None else -1, m.year),
        reverse=True,
    )


def get_releases(movie: Movie, language: Language) -> list[str | None]:
    """Collect distinct release links in site order.

    Args:
        movie: The chosen search result.
        language: Requested subtitle language.

    Returns:
        list[str | None]: Matching release URLs in site order. A missing link
            keeps its position as None so later releases stay in place.

    Raises:
        YifyError: If the movie page is unavailable or has no matching releases.
    """
    page = _page(f"{config.ROOT_URL}/movie-imdb/{movie.imdb_id}")
    available: set[str] = set()
    links: list[str | None] = []
    seen: set[str] = set()
    for row in page.select("tr[data-id]"):
        label = row.select_one("span.sub-lang")
        if label is None:
            continue
        name = label.get_text(strip=True).lower()
        available.add(name)
        if name != language.lower():
            continue
        link = row.select_one(f'a[href^="/subtitles/"], a[href^="{config.ROOT_URL}/subtitles/"]')
        href = link.get("href") if link else None
        if not isinstance(href, str):
            links.append(None)
            continue
        url = config.ROOT_URL + href.removeprefix(config.ROOT_URL)
        if url not in seen:
            links.append(url)
            seen.add(url)

    if not available:
        raise YifyError("Unexpected movie page. Could not find the subtitle table.")
    if not links:
        other = [lang.value for lang in Language if lang.lower() in available]
        hint = f" Try {' or '.join(other)}." if other else ""
        raise YifyError(f"No {language} subtitles available for this movie.{hint}")
    return links


def download_archive(release_url: str | None) -> bytes:
    """Follow a release's encoded download button or older direct link.

    Args:
        release_url: Detail page from the selected movie's subtitle table.

    Returns:
        bytes: The complete ZIP archive for the selected release.

    Raises:
        YifyError: If the release link, page or download URL is invalid or unavailable.
        ArchiveError: If the response is not a ZIP.
    """
    if release_url is None:
        raise YifyError("Missing subtitle release link on the movie page.")
    page = _page(release_url)
    button = page.select_one("a#btn-download-subtitle, a.btn-icon.download-subtitle")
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
    data = _fetch(url, limit=config.MAX_ARCHIVE_BYTES)
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise ArchiveError("Invalid subtitle archive.")
    return data


def _check_response(response: requests.Response, **_: object) -> None:
    """Reject errors before Requests can buffer a redirect body to prepare its next URL."""
    if response.status_code != 200:
        response.close()
        location = response.url.partition("?")[0]
        raise YifyError(f"HTTP {response.status_code} loading {location}")


def _fetch(url: str, *, limit: int) -> bytes:
    """Read a bounded response without following redirects off the validated URL.

    Args:
        url: Validated page or archive URL.
        limit: Maximum response bytes after HTTP decompression.

    Returns:
        bytes: The response body after HTTP decompression.

    Raises:
        YifyError: If the request fails or exceeds the size limit.
    """
    location = url.partition("?")[0]
    try:
        with requests.get(
            url,
            timeout=config.TIMEOUT,
            stream=True,
            allow_redirects=False,
            hooks={"response": _check_response},
        ) as response:
            data = bytearray()
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if len(data) + len(chunk) > limit:
                    raise YifyError(f"Response too large from {location}")
                data.extend(chunk)
            return bytes(data)
    except requests.RequestException as exc:
        raise YifyError(f"Could not load {location} ({type(exc).__name__})") from exc


def _page(url: str) -> BeautifulSoup:
    """Fetch a YIFY page and parse its UTF-8 HTML.

    Returns:
        BeautifulSoup: The parsed HTML document.

    Raises:
        YifyError: If the request fails or the page exceeds the size limit.
    """
    html = _fetch(url, limit=config.MAX_HTML_BYTES)
    return BeautifulSoup(html.decode("utf-8", errors="replace"), "html.parser")
