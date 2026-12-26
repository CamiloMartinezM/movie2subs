"""Exercise search, movie and release pages with mocked HTTP responses."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Never

import pytest
import requests
from requests.adapters import HTTPAdapter
from urllib3.response import HTTPResponse

from movie2subs import config, yify
from movie2subs.custom_types import Language, Movie
from movie2subs.exceptions import YifyError

from .helpers import (
    ARCHIVE,
    FIRST,
    FIXTURES,
    FOLDER,
    MOVIE,
    SEARCH,
    SECOND,
    SITE,
    SRT,
    Pages,
    archive,
    guided,
    run_cli,
)


def test_encoded_link(pages: Pages, tmp_path: Path) -> None:
    """Decode the current download button and save the SRT bytes unchanged."""
    pages[SITE + "/movie-imdb/tt1160419"] = pages[MOVIE]
    result = guided("Dune", "en", "1", "1")
    output = tmp_path / "English subtitles for Dune (2021)"
    assert (output / "Subtitle1_en_Dune(2021).srt").read_bytes() == SRT
    assert result == 0


def test_search_failure(pages: Pages, capsys: pytest.CaptureFixture[str]) -> None:
    """Do not claim success or report zero movies for an HTTP error."""
    pages[SEARCH] = 503
    assert guided("Dune", "en") == 1
    assert "503" in capsys.readouterr().err


def test_query_encoding(pages: Pages) -> None:
    """Keep punctuation and Unicode as part of the movie search."""
    pages[SITE + "/search/D%C3%BCne%20%231%2F2%3F"] = pages.pop(SEARCH)
    assert guided("Düne #1/2?", "en", "2", "1") == 0


def test_interleaved_languages(
    pages: Pages, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Count distinct matching releases across the table and report a shortfall."""
    second_zip = "https://subtitles.yts-subs.com/subtitles/second.zip"
    pages[SECOND] = f'<a class="btn-icon download-subtitle" href="{second_zip}"></a>'.encode()
    pages[second_zip] = archive({"film.srt": b"another release"})
    assert guided("Dune", "en", "2", "3") == 0
    assert (tmp_path / FOLDER / "Subtitle2_en_Dune(1984).srt").read_bytes() == b"another release"
    assert "only 2" in capsys.readouterr().err.lower()


def test_unavailable_language(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Never download a different language or leave an empty movie folder."""
    assert guided("Dune", "de", "2", "1") == 1
    assert "No German subtitles" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_timeout(pages: Pages, capsys: pytest.CaptureFixture[str]) -> None:
    """Explain a search timeout without an uncaught network exception."""
    pages[SEARCH] = TimeoutError()
    assert guided("Dune", "en") == 1
    assert "timeout" in capsys.readouterr().err.lower()


def test_reject_foreign_release_before_fetching_it() -> None:
    """Keep the download entry point restricted to YIFY release pages."""
    with pytest.raises(YifyError, match="Invalid subtitle release URL"):
        yify.download_archive("https://invalid.test/subtitles/dune")


def test_release_redirect_redacts_query(pages: Pages, capsys: pytest.CaptureFixture[str]) -> None:
    """Reject redirects from a detail page without printing its query parameters."""
    movie = (FIXTURES / "movie.html").read_bytes()
    pages[MOVIE] = movie.replace(b"dune-en-1", b"dune-en-1?token=private")
    pages[FIRST + "?token=private"] = 302
    assert run_cli("Dune", "-y", "1984") == 1
    error = capsys.readouterr().err
    assert FIRST in error and "302" in error
    assert "private" not in error


def test_archive_timeout_redacts_query(pages: Pages, capsys: pytest.CaptureFixture[str]) -> None:
    """Report a ZIP timeout without exposing a signed URL."""
    signed = ARCHIVE + "?token=private"
    pages[FIRST] = f'<a id="btn-download-subtitle" href="{signed}"></a>'.encode()
    pages[signed] = requests.Timeout(signed)
    assert run_cli("Dune", "-y", "1984") == 1
    error = capsys.readouterr().err
    assert ARCHIVE in error and "Timeout" in error
    assert "private" not in error


@pytest.mark.parametrize("rating", ["10", "N/A", "8"])
def test_sorting(pages: Pages, tmp_path: Path, rating: str) -> None:
    """Sort numbers, missing ratings and ties without mixing movie attributes."""
    search = (FIXTURES / "search.html").read_text(encoding="utf-8")
    pages[SEARCH] = search.replace("6.2", rating).encode()
    position = "1" if rating == "10" else "2"
    assert guided("Dune", "en", position, "1") == 0
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").is_file()


@pytest.mark.parametrize(
    ("url", "html", "message"),
    [
        (
            SEARCH,
            b"<title>Subtitles search results for 'Dune', page 1</title>",
            "No available movies",
        ),
        (SEARCH, b"<body>temporary service error</body>", "Unexpected movie search"),
        (MOVIE, b"<table><tr data-id='1'></tr></table>", "subtitle table"),
        (MOVIE, b"<tr data-id='1'><span class='sub-lang'>English</span></tr>", "release link"),
        (FIRST, b"<div>Maintenance</div>", "download button"),
        (FIRST, b'<a id="btn-download-subtitle" data-link="%%%"></a>', "Invalid encoded"),
        (
            FIRST,
            b'<a id="btn-download-subtitle" href="https://invalid.test/a.zip"></a>',
            "Invalid subtitle",
        ),
        (
            FIRST,
            b'<a id="btn-download-subtitle" href="http://subtitles.yts-subs.com/a.zip"></a>',
            "Invalid subtitle",
        ),
        (ARCHIVE, b"<html>not an archive</html>", "Invalid subtitle archive"),
    ],
)
def test_invalid_responses(
    pages: Pages,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    url: str,
    html: bytes,
    message: str,
) -> None:
    """Distinguish empty searches from malformed pages, off-site links and invalid ZIPs."""
    pages[url] = html
    assert guided("Dune", "en", "2", "1") == 1
    output = capsys.readouterr().err
    assert message in output
    assert "Done" not in output
    assert not list(tmp_path.rglob("*.srt"))


@pytest.mark.parametrize(
    "change",
    [
        (b'class="media-body"', b'class="missing"'),
        (b"h3", b"h2"),
        (b"/movie-imdb/", b"//invalid.test/"),
        (b"year", b"month"),
    ],
)
def test_invalid_movie_cards(
    pages: Pages, capsys: pytest.CaptureFixture[str], change: tuple[bytes, bytes]
) -> None:
    """Reject incomplete movie cards and links to other sites before selecting a movie."""
    search = (FIXTURES / "search.html").read_bytes()
    pages[SEARCH] = search.replace(*change)
    assert guided("Dune", "en") == 1
    assert "Unexpected movie search" in capsys.readouterr().err


@pytest.mark.parametrize("limit", ["MAX_HTML_BYTES", "MAX_ARCHIVE_BYTES", "MAX_UNPACKED_BYTES"])
def test_size_limits(
    monkeypatch: pytest.MonkeyPatch, limit: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fail safely when streamed data or expanded contents exceed the limit."""
    monkeypatch.setattr(config, limit, 10)
    assert guided("Dune", "en", "2", "1") == 1
    output = capsys.readouterr().err
    assert "too large" in output or "extraction limits" in output


def test_unrequested_missing_link(pages: Pages, tmp_path: Path) -> None:
    """A broken later row must not block an earlier valid release."""
    movie = (FIXTURES / "movie.html").read_bytes()
    pages[MOVIE] = movie.replace(b'href="/subtitles/dune-en-2"', b"")
    assert guided("Dune", "en", "2", "1") == 0
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT


def test_archive_redirect_body(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Reject archive redirects before following a location or consuming its unbounded body."""

    class UnreadableBody(io.BytesIO):
        """Detect reads of the redirect body."""

        def read(self, size: int | None = -1, /) -> Never:
            """Guard against reading the redirect body.

            Returns:
                Never: Any attempt to read the body fails the test.
            """
            pytest.fail(f"Read a redirect response body with size {size}")

    def redirect(
        adapter: HTTPAdapter, request: requests.PreparedRequest, **_: object
    ) -> requests.Response:
        """Simulate an HTTP redirect.

        Returns:
            requests.Response: A 302 response whose body must stay unread.
        """
        raw = HTTPResponse(
            body=UnreadableBody(b"redirect"),
            status=302,
            headers={"Location": "https://invalid.test/"},
            preload_content=False,
        )
        return adapter.build_response(request, raw)

    monkeypatch.setattr(HTTPAdapter, "send", redirect)
    assert guided("Dune", "en", "2", "1") == 1
    assert "302" in capsys.readouterr().err


def test_relative_links_keep_each_movie_and_release_together(pages: Pages, tmp_path: Path) -> None:
    """Resolve relative URLs against each page's base and deduplicate equivalent links."""
    search = (FIXTURES / "search.html").read_bytes()
    pages[SEARCH] = b'<base href="/movie-imdb/">' + search.replace(b"/movie-imdb/", b"")
    movie = (FIXTURES / "movie.html").read_bytes()
    pages[MOVIE] = b'<base href="/subtitles/">' + movie.replace(
        b'<a href="/subtitles/dune-en-1">',
        b'<a href=" #top">Top</a><a href="/subtitles/">All</a><a href="dune-en-1#top">',
    )
    second_zip = "https://subtitles.yts-subs.com/subtitles/other.zip"
    pages[SECOND] = f'<a id="btn-download-subtitle" href="{second_zip}"></a>'.encode()
    pages[second_zip] = archive({"second.srt": b"second release"})
    assert run_cli("Dune", "--year", "1984", "--count", "2") == 0
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT
    assert (tmp_path / FOLDER / "Subtitle2_en_Dune(1984).srt").read_bytes() == b"second release"


def test_foreign_base_cannot_redirect_a_movie_link(
    pages: Pages, capsys: pytest.CaptureFixture[str]
) -> None:
    """Reject apparently local movie links that resolve to an untrusted host."""
    pages[SEARCH] = b'<base href="https://invalid.test/">' + (FIXTURES / "search.html").read_bytes()
    assert run_cli("Dune", "--year", "1984") == 1
    assert "Unexpected movie search" in capsys.readouterr().err


def test_movie_metadata_stays_with_the_first_listing_link(pages: Pages) -> None:
    """Keep title fragments together and ignore unrelated headings and secondary links."""
    pages[SEARCH] = b"""
        <li class="media-movie-clickable">
          <h3 class="media-heading">Unrelated</h3>
          <div class="media-body">
            <a href="/movie-imdb/tt0087182">
              <h3 class="media-heading">  D<em>un</em>e  </h3>
              <span class="movinfo-section">1984 year</span>
            </a>
            <a href="/movie-imdb/tt1160419">
              <h3 class="media-heading">Another title</h3>
              <span class="movinfo-section">2021 year</span>
            </a>
          </div>
        </li>
    """
    assert yify.search_movies("Dune") == [Movie("Dune", 1984, None, "tt0087182")]


def test_release_rows_preserve_missing_slots_and_deduplicate_per_language(pages: Pages) -> None:
    """Choose one link per row and never fill missing slots from another row."""
    pages[MOVIE] = b"""
        <tr data-id="1"><td><span class="sub-lang"> English </span></td></tr>
        <tr data-id="2"><td><span class="sub-lang">English</span><a href="#top">Top</a></td></tr>
        <tr data-id="3"><td><span class="sub-lang">Span<i> ish </i></span>
          <a href="/subtitles/dune-en-1">Bilingual</a></td></tr>
        <tr data-id="4"><td><span class="sub-lang">Eng<b>lish</b></span>
          <a href="/subtitles/dune-en-1#info">Bilingual</a></td></tr>
        <tr data-id="5"><td><span class="sub-lang">English</span>
          <a href="/subtitles/dune-en-1">Duplicate</a>
          <a href="/subtitles/dune-en-2">Other</a></td></tr>
    """
    movie = Movie("Dune", 1984, None, "tt0087182")
    assert yify.get_releases(movie, Language.EN) == [None, None, FIRST]
    assert yify.get_releases(movie, Language.ES) == [FIRST]


def test_invalid_release_is_not_replaced(pages: Pages, capsys: pytest.CaptureFixture[str]) -> None:
    """Leave a broken first row in place even when the next release has a working URL."""
    pages[MOVIE] = b"""
        <tr data-id="1"><td><span class="sub-lang">English</span></td>
          <td><a href="//invalid.test/subtitles/unrelated">Other</a></td></tr>
        <tr data-id="2"><td><span class="sub-lang">English</span></td>
          <td><a href="/subtitles/dune-en-1">Dune</a></td></tr>
    """
    del pages[FIRST]
    assert run_cli("Dune", "--year", "1984") == 1
    assert "Missing subtitle release link" in capsys.readouterr().err


def test_duplicate_movie_cards(pages: Pages, tmp_path: Path) -> None:
    """Treat repeated links to one IMDb ID as a single match."""
    search = (FIXTURES / "search.html").read_bytes()
    pages[SEARCH] = search + search.replace(b"tt0087182", b"tt0087182/")
    assert run_cli("Dune", "--year", "1984") == 0
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").is_file()


def test_exact_punctuation(pages: Pages, tmp_path: Path) -> None:
    """Preserve quotation marks when matching and sanitize them only on disk."""
    pages[SITE + "/search/Say%20%22Hi%22"] = (
        (FIXTURES / "search.html").read_bytes().replace(b">Dune</h3>", b">Say &quot;Hi&quot;</h3>")
    )
    assert run_cli('  Say  "Hi" ', "--year", "1984") == 0
    assert (
        tmp_path / "English subtitles for Say Hi (1984)" / "Subtitle1_en_Say._Hi_(1984).srt"
    ).is_file()
