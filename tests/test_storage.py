"""Verify subtitle contents, archive safety and cleanup in real temporary folders."""

from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path
from typing import Never
from unittest.mock import patch

import pytest

from subtitles_downloader import storage
from subtitles_downloader.storage import get_download_path

from .helpers import (
    ARCHIVE,
    FIRST,
    FIXTURES,
    FOLDER,
    SEARCH,
    SRT,
    Pages,
    archive,
    guided,
    run_cli,
)


def test_nested_members(pages: Pages, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Save nested subtitle files without replacing old output or renaming a README."""
    pages[FIRST] = (
        f'<div class="col-xs-12"><a class="btn-icon download-subtitle" href="{ARCHIVE}"></a></div>'.encode()
    )
    pages[ARCHIVE] = archive(
        {"cd1/film.srt": SRT, "cd2/film.SRT": b"part two", "readme.txt": b"ignore"}
    )
    folder = tmp_path / FOLDER
    folder.mkdir()
    existing = folder / "Subtitle1_en_Dune(1984).srt"
    existing.write_bytes(b"old")
    assert guided("Dune", "en", "2", "1") == 0
    output = capsys.readouterr().out
    assert "Archives downloaded: 1" in output
    assert "Files saved: 2" in output
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == {
        existing.name: b"old",
        "Subtitle2_en_Dune(1984).srt": SRT,
        "Subtitle3_en_Dune(1984).srt": b"part two",
    }


def test_filename_and_missing_downloads(
    pages: Pages, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Create missing parent directories and handle Windows-reserved punctuation."""
    search = (FIXTURES / "search.html").read_bytes()
    pages[SEARCH] = search.replace(b">Dune</h3>", b">Dune: Part Two</h3>")
    downloads = tmp_path / "Downloads"
    monkeypatch.setattr(storage, "get_download_path", lambda: downloads)
    assert guided("Dune", "en", "2", "1") == 0
    folder = downloads / "English subtitles for Dune Part Two (1984)"
    assert (folder / "Subtitle1_en_Dune_.Part.Two(1984).srt").read_bytes() == SRT


@pytest.mark.skipif(sys.platform != "linux", reason="Uses the Linux desktop's XDG settings")
def test_localized_downloads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Save guided downloads in the configured folder without creating ~/Downloads."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    config = tmp_path / ".config"
    config.mkdir()
    (config / "user-dirs.dirs").write_text(
        'XDG_DESKTOP_DIR="$HOME/Escritorio"\nXDG_DOWNLOAD_DIR="$HOME/Descargas"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(storage, "get_download_path", get_download_path)

    assert guided("Dune", "en", "2", "1") == 0
    subtitle = tmp_path / "Descargas" / FOLDER / "Subtitle1_en_Dune(1984).srt"
    assert subtitle.read_bytes() == SRT
    assert not (tmp_path / "Downloads").exists()


@pytest.mark.skipif(sys.platform != "linux", reason="Uses the Linux desktop's XDG settings")
def test_relocated_downloads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Follow an absolute path in a custom config directory unless -o overrides it."""
    home = tmp_path / "home"
    config = tmp_path / "config"
    downloads = tmp_path / "Mis descargas"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    config.mkdir()
    (config / "user-dirs.dirs").write_text(f'XDG_DOWNLOAD_DIR="{downloads}"\n', encoding="utf-8")
    monkeypatch.setattr(storage, "get_download_path", get_download_path)

    assert run_cli("Dune", "-y", "1984") == 0
    assert (downloads / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT
    assert run_cli("Dune", "-y", "1984", "-o", str(tmp_path / "chosen")) == 0
    assert (tmp_path / "chosen" / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT
    assert not (home / "Downloads").exists()


@pytest.mark.parametrize("path", ["../outside.srt", "/outside.srt", r"C:\outside.srt", r"..\other"])
def test_unsafe_members(pages: Pages, tmp_path: Path, path: str) -> None:
    """Reject unsafe paths before publishing any file from that archive."""
    pages[ARCHIVE] = archive({"good.srt": SRT, path: b"bad"})
    assert guided("Dune", "en", "2", "1") == 1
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
    pages[ARCHIVE] = archive(entries)
    assert guided("Dune", "en", "2", "1") == 1
    assert not list((tmp_path / FOLDER).iterdir())
    output = capsys.readouterr().out
    assert "Archives downloaded: 1" in output
    assert "Files saved: 0" in output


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

    def fail_publish(source: Path, target: Path) -> Never:
        """Simulate a filesystem rejecting publication of a completed temporary file.

        Returns:
            Never: Every attempt to publish the file raises PermissionError.
        """
        raise PermissionError(f"Cannot publish {source} to {target}")

    monkeypatch.setattr(Path, "replace", fail_publish)
    assert guided("Dune", "en", "2", "1") == 1
    assert "Cannot publish" in capsys.readouterr().err
    assert {p.name: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == {
        "keep": b"important",
        "Subtitle1.zip": b"old zip",
        "Subtitle1_en_Dune(1984).srt": b"old subtitle",
    }


def test_invalid_destination(pages: Pages, tmp_path: Path) -> None:
    """Validate the destination before requesting the archive."""
    del pages[ARCHIVE]
    (tmp_path / FOLDER).write_bytes(b"do not replace")
    assert guided("Dune", "en", "2", "1") == 1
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
    assert guided("Dune", "en", "2", "1") == 1
    assert not list(other.iterdir())


def test_bad_compressed_data(pages: Pages, capsys: pytest.CaptureFixture[str]) -> None:
    """Report a corrupt compressed member as an archive failure."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_LZMA) as archive:
        archive.writestr("film.srt", SRT)
    broken = bytearray(data.getvalue())
    # Corrupt the LZMA property byte after the local file header, name and version.
    broken[30 + len("film.srt") + 4] = 255
    pages[ARCHIVE] = bytes(broken)
    assert guided("Dune", "en", "2", "1") == 1
    assert "archive" in capsys.readouterr().err.lower()


def test_platform_download_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Respect the Windows known folder and the default path on an unconfigured desktop."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    if sys.platform == "win32":
        monkeypatch.setenv("WIN_PD_OVERRIDE_DOWNLOADS", str(tmp_path / "Relocated"))
        assert get_download_path() == tmp_path / "Relocated"
    else:
        assert get_download_path() == tmp_path / "Downloads"


def test_unknown_download_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Explain how to recover when the system cannot locate Downloads."""
    monkeypatch.setattr(storage, "get_download_path", get_download_path)
    with patch.object(storage, "user_downloads_path", side_effect=ValueError("no folder")):
        assert run_cli("Dune", "-y", "1984") == 1
        assert "--output" in capsys.readouterr().err
        assert run_cli("Dune", "-y", "1984", "-o", str(tmp_path)) == 0
    assert (tmp_path / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT


def test_unwritable_destination(
    pages: Pages,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Discover an unwritable directory before fetching any archives."""
    del pages[FIRST]
    folder = tmp_path / "read only"
    folder.mkdir()
    with patch("tempfile.TemporaryFile", side_effect=PermissionError("read only")):
        assert run_cli("Dune", "-y", "1984", "-o", str(folder)) == 1
    assert "read only" in capsys.readouterr().err


def test_unknown_home_directory(
    pages: Pages,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Explain a destination whose home directory cannot be expanded."""
    del pages[FIRST]
    monkeypatch.chdir(tmp_path)
    with patch.object(Path, "expanduser", side_effect=RuntimeError("unknown home")):
        assert run_cli("Dune", "-y", "1984", "-o", "~missing/subs") == 2
    assert "missing" in capsys.readouterr().err
