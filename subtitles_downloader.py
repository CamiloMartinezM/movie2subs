"""Search YIFY and download subtitle files from an interactive terminal."""

from __future__ import annotations

import base64
import io
import lzma
import re
import stat
import sys
import tempfile
import zipfile
import zlib
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
from colorama import Cursor, Fore, Style, just_fix_windows_console
from colorama.ansi import clear_screen
from prettytable import PrettyTable

import give_console_width

ROOT_URL = "https://www.yts-subs.com"
LANGUAGES = {"en": "English", "es": "Spanish", "de": "German"}
TIMEOUT = (5, 20)  # Connection and read timeouts in seconds.
MAX_HTML_BYTES = 5 * 1024**2
MAX_ARCHIVE_BYTES = 10 * 1024**2
MAX_UNPACKED_BYTES = 50 * 1024**2
MAX_ENTRIES = 100
INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')

CONSOLE_WIDTH = give_console_width.main()
TITLE = "YIFY Subtitles Downloader"
AUTHOR = "By Camilo Martínez M."
OK = f"[{Style.BRIGHT}{Fore.GREEN}+{Style.RESET_ALL}]"
ERROR = f"[{Style.BRIGHT}{Fore.RED}x{Style.RESET_ALL}]"
DONE = f"{Fore.GREEN}Done{Style.RESET_ALL}"


class DownloadError(Exception):
    """Describe an expected failure that the CLI can report to the user."""


@dataclass(frozen=True)
class Movie:
    """Keep the movie's IMDb link with its display information through sorting."""

    title: str
    year: str
    score: float | None
    url: str


def _show_title() -> None:
    """Clear an interactive console and print the title and author."""
    if sys.stdout.isatty():
        just_fix_windows_console()
        print(clear_screen() + Cursor.POS(), end="")
    print("~" * CONSOLE_WIDTH + "\n")
    print(f"{Style.BRIGHT}{Fore.GREEN}{TITLE.center(CONSOLE_WIDTH)}{Style.RESET_ALL}\n")
    print(f"{Style.BRIGHT}{Fore.BLUE}{AUTHOR.rjust(CONSOLE_WIDTH)}{Style.RESET_ALL}")
    print("~" * CONSOLE_WIDTH + "\n")


def _get_user_entries() -> tuple[str, str]:
    """Prompt for a nonempty movie title and one of the three language codes."""
    title = input(f"{OK} What movie can I help you with? > ").strip()
    while not title or title in {".", ".."}:
        title = input(f"{ERROR} Please enter a movie title > ").strip()

    code = input(f"{OK} What language? (es/de/en, Default: en) > ").strip().lower()
    while code and code not in LANGUAGES:
        code = input(f"{ERROR} I didn't get that (es/de/en, Default: en) > ").strip().lower()
    return " ".join(title.split()), code or "en"


def _positive_number(prompt: str, *, maximum: int | None = None) -> int:
    """Repeat the prompt until the user enters a positive integer in range."""
    while True:
        answer = input(prompt).strip()
        try:
            number = int(answer)
        except ValueError:
            prompt = f"{ERROR} I didn't quite get that. Repeat > "
            continue
        if number > 0 and (maximum is None or number <= maximum):
            return number
        prompt = f"{ERROR} That's not possible. Repeat > "


def _check_response(response: requests.Response, **_: object) -> None:
    """Reject errors before Requests can buffer a redirect body to prepare its next URL."""
    if response.status_code != 200:
        response.close()
        location = response.url.partition("?")[0]
        raise DownloadError(f"HTTP {response.status_code} loading {location}")


def _fetch(url: str, *, limit: int) -> bytes:
    """Read a bounded response without following redirects off the validated URL.

    Args:
        url: Validated page or archive URL.
        limit: Maximum response bytes after HTTP decompression.

    Raises:
        DownloadError: If the request fails or exceeds the size limit.
    """
    location = url.partition("?")[0]
    try:
        with requests.get(
            url,
            timeout=TIMEOUT,
            stream=True,
            allow_redirects=False,
            hooks={"response": _check_response},
        ) as response:
            data = bytearray()
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if len(data) + len(chunk) > limit:
                    raise DownloadError(f"Response too large from {location}")
                data.extend(chunk)
            return bytes(data)
    except requests.RequestException as exc:
        raise DownloadError(f"Could not load {location} ({type(exc).__name__})") from exc


def _page(url: str) -> BeautifulSoup:
    """Fetch a YIFY page and parse its UTF-8 HTML."""
    html = _fetch(url, limit=MAX_HTML_BYTES)
    return BeautifulSoup(html.decode("utf-8", errors="replace"), "html.parser")


def _movies(page: BeautifulSoup) -> list[Movie]:
    """Parse each search result as a unit and sort by numeric rating, then year.

    Args:
        page: The search results page.

    Returns:
        Movies in display order, with unrated movies last.

    Raises:
        DownloadError: If the page cannot be recognized as search results.
    """
    movies: list[Movie] = []
    cards = page.select("li.media-movie-clickable")
    for card in cards:
        link = card.select_one("div.media-body > a[href]")
        if link is None:
            continue
        href = link.get("href")
        heading = link.select_one("h3.media-heading")
        if not isinstance(href, str) or heading is None:
            continue
        path = href.removeprefix(ROOT_URL)
        if not re.fullmatch(r"/movie-imdb/tt[0-9]+/?", path):
            continue
        title = " ".join(heading.get_text().replace('"', "").split())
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
            movies.append(Movie(title, year, score, ROOT_URL + path))

    if not movies:
        if not cards and page.title and "subtitles search results" in page.title.get_text().lower():
            return []
        raise DownloadError("Unexpected movie search page. The site layout may have changed.")
    return sorted(
        movies, key=lambda m: (m.score if m.score is not None else -1, m.year), reverse=True
    )


def _select_movie(movies: list[Movie]) -> Movie:
    """Show the numbered results and return the movie at the selected index."""
    table = PrettyTable(["Index", "Movie", "Year", "IMDB Score"])
    table.align["Movie"] = "l"
    for index, movie in enumerate(movies, start=1):
        rating = "-" if movie.score is None else f"{movie.score:g}"
        table.add_row([index, movie.title, movie.year, rating])
    print(f"\n{OK} List of available movies:\n")
    print(table, end="\n\n")
    position = _positive_number(f"{OK} Index of the movie you want > ", maximum=len(movies))
    return movies[position - 1]


def _release_urls(page: BeautifulSoup, language: str) -> list[str | None]:
    """Collect distinct release links from matching rows in site order.

    Args:
        page: The selected movie page.
        language: Full name of the requested language.

    Returns:
        Distinct links, keeping a missing link in its original release position.

    Raises:
        DownloadError: If the subtitle table is unrecognized or the language is absent.
    """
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
        link = row.select_one(f'a[href^="/subtitles/"], a[href^="{ROOT_URL}/subtitles/"]')
        href = link.get("href") if link else None
        if not isinstance(href, str):
            links.append(None)
            continue
        url = ROOT_URL + href.removeprefix(ROOT_URL)
        if url not in seen:
            links.append(url)
            seen.add(url)

    if not available:
        raise DownloadError("Unexpected movie page. Could not find the subtitle table.")
    if not links:
        other = [name for name in LANGUAGES.values() if name.lower() in available]
        hint = f" Try {' or '.join(other)}." if other else ""
        raise DownloadError(f"No {language} subtitles available for this movie.{hint}")
    return links


def _archive_url(page: BeautifulSoup) -> str:
    """Read the encoded download button or the older direct ZIP link.

    Args:
        page: A subtitle release page.

    Raises:
        DownloadError: If the download link is missing, malformed or off-site.
    """
    button = page.select_one("a#btn-download-subtitle, a.btn-icon.download-subtitle")
    if button is None:
        raise DownloadError("Missing subtitle download button.")
    encoded = button.get("data-link")
    url = button.get("href")
    if isinstance(encoded, str):
        try:
            url = base64.b64decode(encoded.strip(), validate=True).decode("utf-8")
        except ValueError as exc:
            raise DownloadError("Invalid encoded subtitle link.") from exc

    if not isinstance(url, str) or not re.fullmatch(
        r"https://(?:subtitles|www)\.yts-subs\.com/[^?#\s\\]+\.zip(?:\?[^#\s\\]*)?", url
    ):
        raise DownloadError("Invalid subtitle archive URL.")
    return url


def _get_download_path() -> Path:
    """Locate Downloads, respecting a relocated Windows known folder."""
    if sys.platform == "win32":
        import ctypes
        from uuid import UUID

        folder_id = UUID("374DE290-123F-4565-9164-39C4925E467B")
        guid = ctypes.create_string_buffer(folder_id.bytes_le)
        path = ctypes.c_wchar_p()
        try:
            result = ctypes.windll.shell32.SHGetKnownFolderPath(guid, 0, None, ctypes.byref(path))
            if result or not path.value:
                raise DownloadError("Could not locate the Windows Downloads folder.")
            return Path(path.value)
        finally:
            ctypes.windll.ole32.CoTaskMemFree(path)
    return Path.home() / "Downloads"


def _create_folder(movie: Movie, language: str) -> Path:
    """Create the movie folder and reject links that could redirect output."""
    downloads = _get_download_path()
    title = INVALID_FILENAME_CHARS.sub("", movie.title)
    folder = downloads / f"{language} subtitles for {title} ({movie.year})"
    folder.mkdir(parents=True, exist_ok=True)
    if folder.is_symlink() or folder.resolve().parent != downloads.resolve():
        raise DownloadError(f"Unsafe destination folder {folder}")
    return folder


def _read_subtitles(data: bytes) -> list[bytes]:
    """Validate an archive and read SRT bytes without extracting remote paths.

    Args:
        data: A bounded response from the archive host.

    Returns:
        Nonempty subtitle files in archive order.

    Raises:
        DownloadError: If the archive is invalid, unsafe or lacks subtitle files.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > MAX_ENTRIES or sum(m.file_size for m in members) > MAX_UNPACKED_BYTES:
                raise DownloadError("Subtitle archive exceeds extraction limits.")
            files: list[bytes] = []
            for member in members:
                path = PureWindowsPath(member.filename)
                if path.anchor or ".." in path.parts or stat.S_ISLNK(member.external_attr >> 16):
                    raise DownloadError("Unsafe path in subtitle archive.")
                if member.is_dir() or path.suffix.lower() != ".srt":
                    continue
                if member.flag_bits & 1:
                    raise DownloadError("Encrypted subtitle archive.")
                # Bound decompression even when the ZIP metadata is inaccurate.
                with archive.open(member) as source:
                    content = source.read(member.file_size + 1)
                if len(content) != member.file_size:
                    raise DownloadError("Incomplete subtitle file in archive.")
                files.append(content)
    except (
        zipfile.BadZipFile,
        NotImplementedError,
        zlib.error,
        lzma.LZMAError,
        EOFError,
        UnicodeError,
    ) as exc:
        raise DownloadError("Invalid subtitle archive.") from exc
    if not files or not all(files):
        raise DownloadError("Missing or empty SRT file in subtitle archive.")
    return files


def _save_file(folder: Path, suffix: str, number: int, data: bytes) -> int:
    """Publish complete bytes at the first free subtitle number.

    Args:
        folder: Validated movie folder.
        suffix: Language, title, year and file extension.
        number: First candidate number.
        data: Original subtitle bytes.

    Returns:
        The number used, accounting for files from earlier runs.
    """
    with ExitStack() as cleanup:
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as temp:
            staging = Path(temp.name)
            cleanup.callback(staging.unlink, missing_ok=True)
            temp.write(data)
        while True:
            target = folder / f"Subtitle{number}_{suffix}"
            try:
                # Reserve the name exclusively, including against dangling links.
                target.touch(exist_ok=False)
                break
            except FileExistsError:
                number += 1
        try:
            staging.replace(target)
        except (OSError, KeyboardInterrupt):
            target.unlink(missing_ok=True)
            raise
        return number


def _download_subtitles(movie: Movie, code: str, urls: list[str | None], requested: int) -> int:
    """Download releases sequentially and account for each verified result.

    Args:
        movie: The selected movie.
        code: User's language code.
        urls: Matching release URLs in page order.
        requested: Number of releases requested.

    Returns:
        Zero if all available requested releases succeeded, otherwise one.
    """
    folder = _create_folder(movie, LANGUAGES[code])
    title = INVALID_FILENAME_CHARS.sub("_", movie.title).replace(" ", ".")
    suffix = f"{code}_{title}({movie.year}).srt"
    if requested > len(urls):
        print(f"{OK} Only {len(urls)} of {requested} requested releases available.")

    downloaded = saved = 0
    number = 1
    failed = False
    for index, url in enumerate(urls[:requested], start=1):
        print(f"{OK} Downloading subtitle {index}... ", end="", flush=True)
        try:
            if url is None:
                raise DownloadError("Missing subtitle release link on the movie page.")
            archive_url = _archive_url(_page(url))
            data = _fetch(archive_url, limit=MAX_ARCHIVE_BYTES)
            if not zipfile.is_zipfile(io.BytesIO(data)):
                raise DownloadError("Invalid subtitle archive.")
            downloaded += 1
            for content in _read_subtitles(data):
                number = _save_file(folder, suffix, number, content) + 1
                saved += 1
        except (DownloadError, OSError) as exc:
            print(f"{ERROR} {exc}")
            failed = True
        else:
            print(DONE)

    print(
        f"{OK} Releases requested: {requested} | Archives downloaded: {downloaded} | Files saved: {saved}"
    )
    if failed:
        return 1
    print(f"{Fore.GREEN}Subtitles stored successfully in {folder}!{Style.RESET_ALL}")
    return 0


def main() -> int:
    """Run the interactive downloader and return its process exit status."""
    _show_title()
    try:
        title, code = _get_user_entries()
        movies = _movies(_page(f"{ROOT_URL}/search/{quote(title, safe='')}"))
        if not movies:
            raise DownloadError("No available movies match your entry.")
        movie = _select_movie(movies)
        count = _positive_number(f"{OK} How many subtitles do you want to download? > ")
        urls = _release_urls(_page(movie.url), LANGUAGES[code])
        status = _download_subtitles(movie, code, urls, count)
    except (DownloadError, OSError) as exc:
        print(f"{ERROR} {exc}")
        status = 1
    except (EOFError, KeyboardInterrupt):
        print(f"\n{OK} Quitting...")
        return 130

    try:
        input(f"{OK} Press any key to quit... ")
    except (EOFError, KeyboardInterrupt):
        print(f"\n{OK} Quitting...")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
