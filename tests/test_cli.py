"""Drive the real prompts and HTTP parser with offline pages and temporary files."""

from __future__ import annotations

import io
import runpy
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
import requests
from requests.adapters import HTTPAdapter
from urllib3.response import HTTPResponse

import give_console_width
import subtitles_downloader as app

FIXTURES = Path(__file__).parent / "fixtures"
SITE = "https://www.yts-subs.com"
SEARCH = SITE + "/search/Dune"
MOVIE = SITE + "/movie-imdb/tt0087182"
FIRST = SITE + "/subtitles/dune-en-1"
SECOND = SITE + "/subtitles/dune-en-2"
ARCHIVE = "https://subtitles.yts-subs.com/subtitles/dune-en-1.zip"
FOLDER = "English subtitles for Dune (1984)"
SRT = b"1\r\n00:00:01,000 --> 00:00:02,000\r\nCaf\xe9\r\n"

Pages = dict[str, bytes | int | requests.RequestException]


def _archive(entries: dict[str, bytes]) -> bytes:
    """Build a real in-memory ZIP with the given file names and bytes."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return data.getvalue()


@pytest.fixture(autouse=True)
def pages(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Pages:
    """Isolate downloads and serve local responses at the HTTP adapter boundary."""
    routes: Pages = {
        SEARCH: (FIXTURES / "search.html").read_bytes(),
        MOVIE: (FIXTURES / "movie.html").read_bytes(),
        FIRST: (FIXTURES / "detail.html").read_bytes(),
        ARCHIVE: _archive({"Dune.srt": SRT}),
    }

    def send(
        adapter: HTTPAdapter, request: requests.PreparedRequest, **_: object
    ) -> requests.Response:
        """Return a streaming response or fail immediately on an unexpected URL."""
        assert request.url in routes, f"Unexpected request to {request.url}"
        result = routes[request.url]
        if isinstance(result, requests.RequestException):
            raise result
        body = result if isinstance(result, bytes) else b""
        status = result if isinstance(result, int) else 200
        raw = HTTPResponse(body=io.BytesIO(body), status=status, preload_content=False)
        return adapter.build_response(request, raw)

    monkeypatch.setattr(HTTPAdapter, "send", send)
    monkeypatch.setattr(app, "_get_download_path", lambda: tmp_path)
    return routes


def _run(*answers: str) -> int:
    """Feed answers to the CLI, including Enter at the final pause."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "stdin", io.StringIO("\n".join((*answers, "", ""))))
        return app.main()


def test_remake_selection(tmp_path: Path) -> None:
    """Selecting the older film must use its own IMDb URL and output year."""
    result = _run("Dune", "en", "2", "1")
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT
    assert result == 0


def test_encoded_link(pages: Pages, tmp_path: Path) -> None:
    """Decode the current download button and save the SRT bytes unchanged."""
    pages[SITE + "/movie-imdb/tt1160419"] = pages[MOVIE]
    result = _run("Dune", "en", "1", "1")
    output = tmp_path / "English subtitles for Dune (2021)"
    assert (output / "Subtitle1_en_Dune(2021).srt").read_bytes() == SRT
    assert result == 0


def test_search_failure(pages: Pages, capsys: pytest.CaptureFixture[str]) -> None:
    """Do not claim success or report zero movies for an HTTP error."""
    pages[SEARCH] = 503
    assert _run("Dune", "en") == 1
    assert "503" in capsys.readouterr().out


def test_nested_members(pages: Pages, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Save nested subtitle files without replacing old output or renaming a README."""
    pages[FIRST] = (
        f'<div class="col-xs-12"><a class="btn-icon download-subtitle" href="{ARCHIVE}"></a></div>'.encode()
    )
    pages[ARCHIVE] = _archive(
        {"cd1/film.srt": SRT, "cd2/film.SRT": b"part two", "readme.txt": b"ignore"}
    )
    folder = tmp_path / FOLDER
    folder.mkdir()
    existing = folder / "Subtitle1_en_Dune(1984).srt"
    existing.write_bytes(b"old")
    assert _run("Dune", "en", "2", "1") == 0
    output = capsys.readouterr().out
    assert "Archives downloaded: 1" in output
    assert "Files saved: 2" in output
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == {
        existing.name: b"old",
        "Subtitle2_en_Dune(1984).srt": SRT,
        "Subtitle3_en_Dune(1984).srt": b"part two",
    }


def test_input_validation(tmp_path: Path) -> None:
    """Accept the advertised English default and reject invalid indexes and counts."""
    assert _run("Dune", "", "0", "3", "two", "2", "-1", "no", "1") == 0
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT


def test_query_encoding(pages: Pages) -> None:
    """Keep punctuation and Unicode as part of the movie search."""
    pages[SITE + "/search/D%C3%BCne%20%231%2F2%3F"] = pages.pop(SEARCH)
    assert _run("Düne #1/2?", "en", "2", "1") == 0


def test_interleaved_languages(
    pages: Pages, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Count distinct matching releases across the table and report a shortfall."""
    second_zip = "https://subtitles.yts-subs.com/subtitles/second.zip"
    pages[SECOND] = f'<a class="btn-icon download-subtitle" href="{second_zip}"></a>'.encode()
    pages[second_zip] = _archive({"film.srt": b"another release"})
    assert _run("Dune", "en", "2", "3") == 0
    assert (tmp_path / FOLDER / "Subtitle2_en_Dune(1984).srt").read_bytes() == b"another release"
    assert "only 2" in capsys.readouterr().out.lower()


def test_unavailable_language(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Never download a different language or leave an empty movie folder."""
    assert _run("Dune", "de", "2", "1") == 1
    assert "No German subtitles" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())


def test_failed_release(pages: Pages, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Keep the saved subtitle and report the failed download without claiming success."""
    pages[SECOND] = 404
    assert _run("Dune", "en", "2", "2") == 1
    output = capsys.readouterr().out
    assert "404" in output
    assert "successfully" not in output
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT


def test_timeout(pages: Pages, capsys: pytest.CaptureFixture[str]) -> None:
    """Explain a search timeout without an uncaught network exception."""
    pages[SEARCH] = requests.Timeout()
    assert _run("Dune", "en") == 1
    assert "timeout" in capsys.readouterr().out.lower()


def test_startup_interrupt(
    pages: Pages, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Exit at the first prompt without requesting a page."""
    pages.clear()

    def interrupt(prompt: str) -> str:
        """Simulate Ctrl+C at the first prompt."""
        print(prompt)
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupt)
    assert app.main() == 130
    output = capsys.readouterr().out
    assert "What movie can I help you with?" in output
    assert "Quitting" in output


def test_prompt_order_and_retries(capsys: pytest.CaptureFixture[str]) -> None:
    """Keep the original prompt order through invalid title and language retries."""
    assert _run("  ", "Dune", "unknown", "en", "2", "1") == 0
    output = capsys.readouterr().out
    prompts = ["What movie", "What language", "List of available movies", "Index of", "How many"]
    positions = [output.index(prompt) for prompt in prompts]
    assert positions == sorted(positions)


@pytest.mark.parametrize(("code", "language"), [("es", "Spanish"), ("de", "German")])
def test_other_languages(pages: Pages, tmp_path: Path, code: str, language: str) -> None:
    """Select the matching language and apply its established folder and file names."""
    movie = (FIXTURES / "movie.html").read_bytes()
    pages[MOVIE] = movie.replace(b"Spanish", language.encode())
    pages[SITE + "/subtitles/dune-es"] = pages.pop(FIRST)
    assert _run("Dune", code, "2", "1") == 0
    folder = tmp_path / f"{language} subtitles for Dune (1984)"
    assert (folder / f"Subtitle1_{code}_Dune(1984).srt").read_bytes() == SRT


@pytest.mark.parametrize("rating", ["10", "N/A", "8"])
def test_sorting(pages: Pages, tmp_path: Path, rating: str) -> None:
    """Sort numbers, missing ratings and ties without mixing movie attributes."""
    search = (FIXTURES / "search.html").read_text(encoding="utf-8")
    pages[SEARCH] = search.replace("6.2", rating).encode()
    position = "1" if rating == "10" else "2"
    assert _run("Dune", "en", position, "1") == 0
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").is_file()


def test_filename_and_missing_downloads(
    pages: Pages, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Create missing parent directories and handle Windows-reserved punctuation."""
    search = (FIXTURES / "search.html").read_bytes()
    pages[SEARCH] = search.replace(b">Dune</h3>", b">Dune: Part Two</h3>")
    downloads = tmp_path / "Downloads"
    monkeypatch.setattr(app, "_get_download_path", lambda: downloads)
    assert _run("Dune", "en", "2", "1") == 0
    folder = downloads / "English subtitles for Dune Part Two (1984)"
    assert (folder / "Subtitle1_en_Dune_.Part.Two(1984).srt").read_bytes() == SRT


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
    assert _run("Dune", "en", "2", "1") == 1
    output = capsys.readouterr().out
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
    assert _run("Dune", "en") == 1
    assert "Unexpected movie search" in capsys.readouterr().out


@pytest.mark.parametrize("path", ["../outside.srt", "/outside.srt", r"C:\outside.srt", r"..\other"])
def test_unsafe_members(pages: Pages, tmp_path: Path, path: str) -> None:
    """Reject unsafe paths before publishing any file from that archive."""
    pages[ARCHIVE] = _archive({"good.srt": SRT, path: b"bad"})
    assert _run("Dune", "en", "2", "1") == 1
    assert not [item for item in tmp_path.rglob("*") if item.is_file()]


@pytest.mark.parametrize(
    "entries",
    [{"readme.txt": b"not subtitles"}, {"empty.srt": b""}, {f"{i}.srt": SRT for i in range(101)}],
    ids=["no-subtitles", "empty-subtitle", "too-many-members"],
)
def test_unusable_archives(
    pages: Pages, entries: dict[str, bytes], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Do not publish a file or report success for unusable archives."""
    pages[ARCHIVE] = _archive(entries)
    assert _run("Dune", "en", "2", "1") == 1
    assert not list((tmp_path / FOLDER).iterdir())
    output = capsys.readouterr().out
    assert "Archives downloaded: 1" in output
    assert "Files saved: 0" in output


@pytest.mark.parametrize("limit", ["MAX_HTML_BYTES", "MAX_ARCHIVE_BYTES", "MAX_UNPACKED_BYTES"])
def test_size_limits(
    monkeypatch: pytest.MonkeyPatch, limit: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fail safely when streamed data or expanded contents exceed the limit."""
    monkeypatch.setattr(app, limit, 10)
    assert _run("Dune", "en", "2", "1") == 1
    output = capsys.readouterr().out
    assert "too large" in output or "extraction limits" in output


def test_cleanup_after_disk_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Remove only this run's temporary files when publication fails."""
    folder = tmp_path / FOLDER
    old_folder = folder / "Subtitle1"
    old_folder.mkdir(parents=True)
    (old_folder / "keep").write_bytes(b"important")
    (folder / "Subtitle1.zip").write_bytes(b"old zip")
    (folder / "Subtitle1_en_Dune(1984).srt").write_bytes(b"old subtitle")

    def fail_publish(source: Path, target: Path) -> Path:
        """Simulate a filesystem rejecting publication of a completed temporary file."""
        raise PermissionError(f"Cannot publish {source} to {target}")

    monkeypatch.setattr(Path, "replace", fail_publish)
    assert _run("Dune", "en", "2", "1") == 1
    assert "Cannot publish" in capsys.readouterr().out
    assert {p.name: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == {
        "keep": b"important",
        "Subtitle1.zip": b"old zip",
        "Subtitle1_en_Dune(1984).srt": b"old subtitle",
    }


def test_invalid_destination(pages: Pages, tmp_path: Path) -> None:
    """Validate the destination before requesting the archive."""
    del pages[ARCHIVE]
    (tmp_path / FOLDER).write_bytes(b"do not replace")
    assert _run("Dune", "en", "2", "1") == 1
    assert (tmp_path / FOLDER).read_bytes() == b"do not replace"


def test_linked_folder(pages: Pages, tmp_path: Path) -> None:
    """Refuse to follow a pre-existing movie folder symlink."""
    del pages[ARCHIVE]
    other = tmp_path / "other"
    other.mkdir()
    try:
        (tmp_path / FOLDER).symlink_to(other, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Cannot create directory symlinks here: {exc}")
    assert _run("Dune", "en", "2", "1") == 1
    assert not list(other.iterdir())


def test_terminal_width(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the active terminal width and height in their original order."""
    monkeypatch.setenv("COLUMNS", "102")
    monkeypatch.setenv("LINES", "36")
    assert give_console_width.get_terminal_size() == (102, 36)
    assert give_console_width.main() == 102


def test_terminal_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the original fallback dimensions when no console is available."""
    monkeypatch.delenv("COLUMNS", raising=False)
    monkeypatch.delenv("LINES", raising=False)
    monkeypatch.setattr(sys, "__stdout__", io.StringIO())
    assert give_console_width.get_terminal_size() == (60, 25)


def test_unrequested_missing_link(pages: Pages, tmp_path: Path) -> None:
    """A broken later row must not block an earlier valid release."""
    movie = (FIXTURES / "movie.html").read_bytes()
    pages[MOVIE] = movie.replace(b'href="/subtitles/dune-en-2"', b"")
    assert _run("Dune", "en", "2", "1") == 0
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT


def test_redirect_body(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Reject redirects before following a location or consuming its unbounded body."""

    class UnreadableBody(io.BytesIO):
        """Detect reads of the redirect body."""

        def read(self, size: int | None = -1, /) -> bytes:
            """Fail if the client consumes any redirect content."""
            pytest.fail(f"Read a redirect response body with size {size}")

    def redirect(
        adapter: HTTPAdapter, request: requests.PreparedRequest, **_: object
    ) -> requests.Response:
        """Return a redirect with a body that must stay unread."""
        raw = HTTPResponse(
            body=UnreadableBody(b"redirect"),
            status=302,
            headers={"Location": "https://invalid.test/"},
            preload_content=False,
        )
        return adapter.build_response(request, raw)

    monkeypatch.setattr(HTTPAdapter, "send", redirect)
    assert _run("Dune", "en") == 1
    assert "302" in capsys.readouterr().out


def test_bad_compressed_data(pages: Pages, capsys: pytest.CaptureFixture[str]) -> None:
    """Report a corrupt compressed member as an archive failure."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_LZMA) as archive:
        archive.writestr("film.srt", SRT)
    broken = bytearray(data.getvalue())
    # Corrupt the LZMA property byte after the local file header, name and version.
    broken[30 + len("film.srt") + 4] = 255
    pages[ARCHIVE] = bytes(broken)
    assert _run("Dune", "en", "2", "1") == 1
    assert "archive" in capsys.readouterr().out.lower()


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_script_entrypoint(tmp_path: Path, platform: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the script through its exit guard with isolated platform download paths."""
    import ctypes

    relocated = tmp_path / "Relocated"
    location = ctypes.c_wchar_p(str(relocated))

    def resolve_folder(*args: ctypes.c_void_p) -> int:
        """Return the temporary folder through the Windows API output pointer."""
        ctypes.cast(args[-1], ctypes.POINTER(ctypes.c_wchar_p))[0] = location
        return 0

    # run_path loads a fresh module. Redirect both OS lookups before it starts.
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(sys, "stdin", io.StringIO("Dune\nen\n2\n1\n"))
    with (
        patch.object(ctypes, "windll", create=True) as dlls,
        patch.object(sys, "platform", platform),
    ):
        dlls.shell32.SHGetKnownFolderPath.side_effect = resolve_folder
        with pytest.raises(SystemExit) as result:
            runpy.run_path(app.__file__, run_name="__main__")

    assert result.value.code == 0
    downloads = relocated if platform == "win32" else tmp_path / "Downloads"
    assert (downloads / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT
