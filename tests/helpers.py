"""Shared fixtures and command drivers for offline CLI tests."""

from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
import requests

from subtitles_downloader.cli import app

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


def archive(entries: dict[str, bytes]) -> bytes:
    """Build a ZIP archive in memory.

    Returns:
        bytes: A complete ZIP containing the supplied filenames and contents.
    """
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return data.getvalue()


def run_cli(*arguments: str) -> int:
    """Run the command through Cyclopts.

    Returns:
        int: The exit status captured from SystemExit.
    """
    with pytest.raises(SystemExit) as result:
        app(arguments)
    code = result.value.code
    assert isinstance(code, int)
    return code


def guided(*answers: str) -> int:
    """Supply one line of input per answer to the guided prompts.

    Returns:
        int: The exit status of the guided session.
    """
    with patch.object(sys, "stdin", io.StringIO("\n".join(answers) + "\n")):
        return run_cli()
