"""Measure the console on Windows and POSIX."""

from __future__ import annotations

import shutil


def get_terminal_size() -> tuple[int, int]:
    """Return columns and rows, falling back to the original 60 by 25 console."""
    return shutil.get_terminal_size(fallback=(60, 25))


def main() -> int:
    """Return the width used by the downloader banner."""
    return get_terminal_size()[0]
