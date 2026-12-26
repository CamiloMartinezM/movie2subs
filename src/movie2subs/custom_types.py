"""Types shared by the CLI, YIFY extractors and subtitle storage."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal, TypeVar

PageResult = TypeVar("PageResult")
Shell = Literal["bash", "zsh", "fish", "powershell"]


class Language(StrEnum):
    """Use the member name for CLI codes and its value for YIFY labels."""

    EN = "English"
    ES = "Spanish"
    DE = "German"

    @property
    def code(self) -> str:
        """Get the language code used in prompts and filenames.

        Returns:
            str: The lowercase language code, such as "en".
        """
        return self.name.lower()


@dataclass(frozen=True)
class Movie:
    """Keep the IMDb identity of a movie with its search result."""

    title: str
    year: int
    score: float | None
    imdb_id: str

    @property
    def rating(self) -> str:
        """Format the IMDb score for display.

        Returns:
            str: The numeric score or a dash for an unrated movie.
        """
        return "-" if self.score is None else f"{self.score:g}"

    def matches(self, title: str, *, year: int | None = None) -> bool:
        """Compare a search result with a direct download request.

        Args:
            title: Full title with whitespace already normalized.
            year: Optional release year to distinguish remakes.

        Returns:
            bool: True if the title matches ignoring case and any supplied year matches.
        """
        return self.title.casefold() == title.casefold() and (year is None or year == self.year)
