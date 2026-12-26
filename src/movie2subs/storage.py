"""Choose download destinations and publish validated subtitle files."""

from __future__ import annotations

import io
import lzma
import stat
import tempfile
import zipfile
import zlib
from contextlib import ExitStack
from pathlib import Path, PureWindowsPath

from platformdirs import user_downloads_path

from . import config
from .custom_types import Language, Movie
from .exceptions import ArchiveError, DownloadError


def get_download_path() -> Path:
    """Find the user's Downloads folder.

    Returns:
        Path: The system's Downloads directory, including localized or relocated paths.

    Raises:
        DownloadError: If the system cannot locate the directory.
    """
    try:
        return user_downloads_path()
    except (OSError, RuntimeError, ValueError) as exc:
        raise DownloadError("Could not locate your Downloads folder. Specify --output.") from exc


def prepare_folder(movie: Movie, language: Language, *, output: Path | None = None) -> Path:
    """Create the requested directory or the default per-movie folder.

    Args:
        movie: Selected movie.
        language: Language of the subtitle releases.
        output: Exact destination when the viewer provides one.

    Returns:
        Path: The writable directory where subtitle files will be saved.

    Raises:
        DownloadError: If the default destination is unavailable or unsafe.
        OSError: If the folder cannot be created or written to.
    """
    if output is None:
        downloads = get_download_path()
        title = config.INVALID_FILENAME_CHARS.sub("", movie.title)
        folder = downloads / f"{language} subtitles for {title} ({movie.year})"
        if folder.is_symlink() or folder.resolve().parent != downloads.resolve():
            raise DownloadError(f"Unsafe destination folder {folder}")
    else:
        folder = output
    folder.mkdir(parents=True, exist_ok=True)
    # An existing directory may still reject writes. Check before fetching any ZIPs.
    with tempfile.TemporaryFile(dir=folder):
        return folder


def read_subtitles(data: bytes) -> list[bytes]:
    """Validate an archive and read SRT bytes without extracting remote paths.

    Args:
        data: A bounded response from the archive host.

    Returns:
        list[bytes]: The original contents of each nonempty SRT file in archive order.

    Raises:
        ArchiveError: If the archive is invalid, unsafe or lacks subtitle files.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if (
                len(members) > config.MAX_ENTRIES
                or sum(m.file_size for m in members) > config.MAX_UNPACKED_BYTES
            ):
                raise ArchiveError("Subtitle archive exceeds extraction limits.")
            files: list[bytes] = []
            for member in members:
                path = PureWindowsPath(member.filename)
                if path.anchor or ".." in path.parts or stat.S_ISLNK(member.external_attr >> 16):
                    raise ArchiveError("Unsafe path in subtitle archive.")
                if member.is_dir() or path.suffix.lower() != ".srt":
                    continue
                if member.flag_bits & 1:
                    raise ArchiveError("Encrypted subtitle archive.")
                # Bound decompression even when the ZIP metadata is inaccurate.
                with archive.open(member) as source:
                    content = source.read(member.file_size + 1)
                if len(content) != member.file_size:
                    raise ArchiveError("Incomplete subtitle file in archive.")
                files.append(content)
    except (
        zipfile.BadZipFile,
        NotImplementedError,
        zlib.error,
        lzma.LZMAError,
        EOFError,
        UnicodeError,
    ) as exc:
        raise ArchiveError("Invalid subtitle archive.") from exc
    if not files or not all(files):
        raise ArchiveError("Missing or empty SRT file in subtitle archive.")
    return files


def save_subtitle(
    folder: Path, movie: Movie, language: Language, data: bytes, *, number: int
) -> int:
    """Publish complete bytes at the first free subtitle number.

    Args:
        folder: Validated destination.
        movie: The chosen movie.
        language: Language code for the file.
        data: Original subtitle bytes.
        number: First candidate number.

    Returns:
        int: The number used in the filename after skipping existing files.

    Raises:
        OSError: If writing or publishing the file fails.
    """
    title = config.INVALID_FILENAME_CHARS.sub("_", movie.title).replace(" ", ".")
    suffix = f"{language.code}_{title}({movie.year}).srt"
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
