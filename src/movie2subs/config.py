"""Defaults, limits and terminal styles for movie2subs."""

from __future__ import annotations

import re
from importlib.metadata import version

from rich.theme import Theme

from .custom_types import Language

# Application
TITLE = "movie2subs"
AUTHOR = "Camilo Martínez M."
VERSION = version("movie2subs")
DEFAULT_LANGUAGE = Language.EN
DEFAULT_COUNT = 1

# Requests and extraction
ROOT_URL = "https://www.yts-subs.com"
RELEASE_URL = re.compile(rf"{re.escape(ROOT_URL)}/subtitles/[^/?#\s\\][^#\s\\]*")
TIMEOUT = (5, 20)  # Connect and read timeouts in seconds.
MAX_HTML_BYTES = 5 * 1024**2
MAX_ARCHIVE_BYTES = 10 * 1024**2
MAX_UNPACKED_BYTES = 50 * 1024**2
MAX_ENTRIES = 100
INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')

# Rich layout and styles
PANEL_WIDTH = 72
THEME = Theme(
    {
        "border": "cyan",
        "accent": "bold cyan",
        "muted": "dim",
        "success": "bold green",
        "warning": "yellow",
        "error": "bold red",
        "prompt": "bold",
        "prompt.choices": "cyan",
        "prompt.default": "bold green",
        "status.spinner": "cyan",
        "bar.complete": "cyan",
        "bar.finished": "green",
    }
)
