"""Exercise search, movie and release pages with mocked HTTP responses."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Never

import pytest
import requests
from requests.adapters import HTTPAdapter
from urllib3.response import HTTPResponse

from subtitles_downloader import config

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
    pages[SEARCH] = requests.Timeout()
    assert guided("Dune", "en") == 1
    assert "timeout" in capsys.readouterr().err.lower()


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


def test_redirect_body(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Reject redirects before following a location or consuming its unbounded body."""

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
    assert guided("Dune", "en") == 1
    assert "302" in capsys.readouterr().err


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
