"""Request YIFY pages through site2md and download selected subtitle archives."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Callable
from urllib.parse import quote

import requests
from site2md.html import HtmlPage, RemoteFetchError, extract_html

from . import config, extractors
from .custom_types import Language, Movie, PageResult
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
    url = f"{config.ROOT_URL}/search/{quote(query, safe='')}"
    return _extract(url, extractors.extract_movies)


def get_releases(movie: Movie, language: Language) -> list[str | None]:
    """Select the requested language from the chosen movie's subtitle table.

    Args:
        movie: The chosen search result.
        language: Requested subtitle language.

    Returns:
        list[str | None]: Matching release URLs in site order. A missing link
            keeps its position as None so later releases stay in place.

    Raises:
        YifyError: If the movie page is unavailable or has no matching releases.
    """
    url = f"{config.ROOT_URL}/movie-imdb/{movie.imdb_id}"
    releases = _extract(url, extractors.extract_releases)
    if language.lower() not in releases:
        other = [lang.value for lang in Language if lang.lower() in releases]
        hint = f" Try {' or '.join(other)}." if other else ""
        raise YifyError(f"No {language} subtitles available for this movie.{hint}")
    return releases[language.lower()]


def download_archive(release_url: str | None) -> bytes:
    """Download a bounded ZIP from the selected release's validated download button.

    Args:
        release_url: Detail page from the selected movie's subtitle table.

    Returns:
        bytes: The complete ZIP archive for the selected release.

    Raises:
        YifyError: If a link is missing or invalid, a request fails or the ZIP is too large.
        ArchiveError: If the response is not a ZIP.
    """
    if release_url is None:
        raise YifyError("Missing subtitle release link on the movie page.")
    if not config.RELEASE_URL.fullmatch(release_url):
        raise YifyError("Invalid subtitle release URL.")
    url = _extract(release_url, extractors.extract_archive_url)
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
                if len(data) + len(chunk) > config.MAX_ARCHIVE_BYTES:
                    raise YifyError(f"Response too large from {location}")
                data.extend(chunk)
    except requests.RequestException as exc:
        raise YifyError(f"Could not load {location} ({type(exc).__name__})") from exc

    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise ArchiveError("Invalid subtitle archive.")
    return bytes(data)


def _extract(url: str, extractor: Callable[[HtmlPage], PageResult]) -> PageResult:
    """Apply the downloader's HTML limits and translate site2md request failures.

    Args:
        url: YIFY page to load.
        extractor: Function that interprets this page layout.

    Returns:
        PageResult: The value produced by the selected HTML extractor.

    Raises:
        YifyError: If the page cannot be fetched or interpreted.
    """
    try:
        return extract_html(url, extractor, timeout=config.TIMEOUT, max_bytes=config.MAX_HTML_BYTES)
    except RemoteFetchError as exc:
        location = url.partition("?")[0]
        if exc.reached_limit:
            raise YifyError(f"Response too large from {location}") from exc
        raise YifyError(f"Could not load {location}: {exc}") from exc


def _check_response(response: requests.Response, **_: object) -> None:
    """Reject errors before Requests can buffer a redirect body to prepare its next URL."""
    if response.status_code != 200:
        response.close()
        location = response.url.partition("?")[0]
        raise YifyError(f"HTTP {response.status_code} loading {location}")
