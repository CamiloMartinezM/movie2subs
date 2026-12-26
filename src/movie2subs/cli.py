"""Guide the viewer through a search or download an exact movie match directly."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from contextlib import nullcontext
from io import TextIOWrapper
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter, Token, validators
from cyclopts.completion import ShellDetectionError
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.prompt import InvalidResponse, Prompt
from rich.table import Table
from rich.text import Text

from . import config, storage, yify
from .custom_types import Language, Movie, Shell
from .exceptions import DownloadError

console = Console(theme=config.THEME, highlight=False, markup=False, emoji=False)
errors = Console(theme=config.THEME, stderr=True, highlight=False, markup=False, emoji=False)
app = App(
    name="subs",
    usage="subs [TITLE] [OPTIONS]",
    version=config.VERSION,
    version_flags=("--version", "-V"),
    help_format="plaintext",
    help_formatter="default" if console.is_terminal else "plain",
    error_console=errors,
    error_formatter=None if errors.is_terminal else str,
    group_parameters="Download options",
    help_epilogue=(
        "Examples\n"
        "    subs\n"
        '    subs "Dune" --year 1984 --lang es\n'
        '    subs "The Matrix" -l de -c 3 -o .'
    ),
)


class ChoicePrompt(Prompt):
    """Keep Rich's choice validation and send retry messages to stderr."""

    def on_validate_error(self, value: str, error: InvalidResponse) -> None:
        """Display the reason for retrying the current prompt."""
        errors.print(error, markup=True)


@app.command(name="--install-completion")
def install_completion(*, shell: Shell | None = None) -> int:
    """Install completion without editing the shell profile.

    Args:
        shell: Target shell. Defaults to the detected shell.

    Returns:
        int: 0 on success or 1 if shell detection or installation fails.
    """
    try:
        path = app.install_completion(shell=shell, add_to_startup=False)
    except ShellDetectionError:
        errors.print("Could not detect your shell. Specify --shell explicitly.", style="error")
        return 1
    except OSError as exc:
        errors.print(f"Could not install completion: {exc}", style="error")
        return 1
    console.print("Completion script saved to", str(path), style="success", soft_wrap=True)
    return 0


def section_break(target: Console) -> None:
    """Separate terminal sections while keeping redirected output compact."""
    if target.is_terminal:
        target.line()


def format_details(*parts: Text, separator: str = "  ·  ") -> Text:
    """Fit related phrases to the terminal width.

    Args:
        *parts: Styled phrases to display together.
        separator: Text between phrases when they fit on one line.

    Returns:
        Text: The joined phrases, stacked on separate lines in narrow terminals.
    """
    line = Text(separator).join(parts)
    if console.is_terminal and line.cell_len > console.width:
        return Text("\n").join(parts)
    return line


def ask_for_search() -> tuple[str, Language]:
    """Show the welcome panel and ask for a title and subtitle language.

    Returns:
        tuple[str, Language]: The normalized search title and selected language.
    """
    if console.is_terminal:
        heading = Text.assemble(
            (config.TITLE, "bold"),
            (f"  v{config.VERSION}", "accent"),
            (f"\nBy {config.AUTHOR}", "muted"),
            justify="center",
        )
        padding = (1, 2) if console.height >= 26 else (0, 1)
        console.print(
            Panel(heading, border_style="border", padding=padding, width=config.PANEL_WIDTH)
        )
        console.line()
    while True:
        title = " ".join(Prompt.ask("Movie title", console=console).split())
        if title not in {"", ".", ".."}:
            break
        errors.print("Please enter a movie title.", style="error")

    code = ChoicePrompt.ask(
        "Language",
        choices=[language.code for language in Language],
        case_sensitive=False,
        default=config.DEFAULT_LANGUAGE.code,
        console=console,
    )
    return title, Language[code.upper()]


def ask_for_count() -> int:
    """Ask how many subtitle releases to download.

    Returns:
        int: A positive release count, using the default when the viewer presses Enter.
    """
    while True:
        answer = Prompt.ask(
            "Number of releases", console=console, default=str(config.DEFAULT_COUNT)
        )
        try:
            count = int(answer)
        except ValueError:
            errors.print("Enter a whole number.", style="error")
            continue
        if count > 0:
            return count
        errors.print("Enter a positive number of releases.", style="error")


def show_movies(movies: list[Movie], *, target: Console) -> None:
    """Display search results in the same order used for numbered selection."""
    if not target.is_terminal or target.width < 40:
        for index, movie in enumerate(movies, start=1):
            target.print(
                f"{index}. {movie.title} ({movie.year})  IMDb {movie.rating}",
                soft_wrap=not target.is_terminal,
            )
        return

    table = Table(
        box=box.ROUNDED,
        border_style="muted",
        header_style="accent",
        expand=True,
        width=min(target.width, config.PANEL_WIDTH),
        padding=(0, 2 if target.width >= 52 else 1),
    )
    table.add_column("#", justify="right", style="accent")
    table.add_column("Movie", ratio=3, overflow="fold")
    table.add_column("Year", ratio=1, justify="center", min_width=4, no_wrap=True)
    table.add_column("IMDb", ratio=1, justify="center", min_width=4, no_wrap=True)
    for index, movie in enumerate(movies, start=1):
        table.add_row(str(index), Text(movie.title), str(movie.year), movie.rating)
    target.print(table)


def download_releases(
    movie: Movie,
    language: Language,
    releases: list[str | None],
    folder: Path,
    *,
    count: int,
) -> int:
    """Download releases in site order and report partial results.

    Args:
        movie: The selected search result.
        language: Requested subtitle language.
        releases: All matching release links, including missing links.
        folder: Validated output directory.
        count: Number of releases to attempt.

    Returns:
        int: 0 if all attempted releases succeeded or 1 if any failed.
    """
    if count > len(releases):
        errors.print(
            f"Only {len(releases)} of {count} requested releases available.", style="warning"
        )

    downloaded = saved = 0
    number = 1
    failed = False
    with Progress(
        SpinnerColumn(style="accent"),
        TextColumn("{task.description}"),
        BarColumn(),
        TextColumn("{task.completed:.0f}/{task.total:.0f} releases"),
        console=console,
        redirect_stderr=False,
        disable=not console.is_interactive,
        transient=True,
    ) as progress:
        selected = releases[:count]
        task = progress.add_task("Downloading", total=len(selected))
        for index, url in enumerate(selected, start=1):
            try:
                data = yify.download_archive(url)
                downloaded += 1
                for content in storage.read_subtitles(data):
                    used = storage.save_subtitle(folder, movie, language, content, number=number)
                    number = used + 1
                    saved += 1
            except (DownloadError, OSError) as exc:
                errors.print(f"Release {index} failed: {exc}", style="error")
                failed = True
            progress.advance(task)

    if console.is_terminal:
        noun = "file" if saved == 1 else "files"
        summary = format_details(
            Text(f"{count} requested"),
            Text(f"{downloaded} downloaded"),
            Text(f"{saved} {noun} saved"),
        )
    else:
        summary = Text(
            f"Releases requested: {count}  |  Archives downloaded: {downloaded}  |  Files saved: {saved}"
        )
    console.print(
        summary, style="warning" if failed else "success", soft_wrap=not console.is_terminal
    )
    if saved:
        path = folder.absolute()
        if console.is_terminal and path.is_relative_to(Path.home()):
            path = Path("~") / path.relative_to(Path.home())
        destination = format_details(
            Text("Saved to", style="muted"), Text(str(path)), separator=" "
        )
        console.print(destination, soft_wrap=True)
    return int(failed)


def parse_language(_: type[Language], tokens: Sequence[Token]) -> Language:
    """Accept any capitalization of a supported language code.

    Returns:
        Language: The language identified by the supplied code.

    Raises:
        ValueError: If the language code is unsupported.
    """
    try:
        return Language[tokens[0].value.upper()]
    except KeyError as exc:
        choices = ", ".join(language.code for language in Language)
        raise ValueError(f"Choose a language code from {choices}.") from exc


def parse_year(_: type[int], tokens: Sequence[Token]) -> int:
    """Check all four digits before Cyclopts can round a fractional year.

    Returns:
        int: The requested release year.

    Raises:
        ValueError: If the input is not a four-digit year from 1000 to 9999.
    """
    value = tokens[0].value
    if len(value) != 4 or not value.isdecimal() or int(value) < 1000:
        raise ValueError("Enter a four-digit year.")
    return int(value)


def parse_count(_: type[int], tokens: Sequence[Token]) -> int:
    """Require decimal digits so Cyclopts cannot round a fractional count.

    Returns:
        int: The release count before Cyclopts checks that it is positive.

    Raises:
        ValueError: If the input is empty or contains nondecimal characters.
    """
    value = tokens[0].value
    if not value.isdecimal():
        raise ValueError("Enter a whole number using decimal digits.")
    return int(value)


def parse_output(_: type[Path], tokens: Sequence[Token]) -> Path:
    """Parse the output directory supplied on the command line.

    Returns:
        Path: The requested directory with any leading home directory shortcut expanded.

    Raises:
        ValueError: If the path is blank or the home directory cannot be resolved.
    """
    value = tokens[0].value
    if not value.strip():
        raise ValueError("Specify a directory or use '.' for the current directory.")
    try:
        return Path(value).expanduser()
    except RuntimeError as exc:
        raise ValueError(f"Could not expand the home directory in {value}.") from exc


@app.default
def download(
    title: str | None = None,
    /,
    *,
    language: Annotated[
        Language | None, Parameter(alias=("--lang", "-l"), converter=parse_language)
    ] = None,
    year: Annotated[int | None, Parameter(alias="-y", converter=parse_year)] = None,
    count: Annotated[
        int | None, Parameter(alias="-c", converter=parse_count, validator=validators.Number(gt=0))
    ] = None,
    output: Annotated[Path | None, Parameter(alias="-o", converter=parse_output)] = None,
) -> int:
    """Download YIFY subtitles. Run without arguments for a guided search.

    Args:
        title: Full movie title for a non-interactive download.
        language: Subtitle language. Defaults to English (en).
        year: Four-digit release year to distinguish remakes.
        count: Number of subtitle releases. Defaults to one.
        output: Override the movie folder in Downloads.

    Returns:
        int: 0 on success, 1 on search or download failure, 2 for invalid or
            ambiguous input, or 130 on cancellation.
    """
    guided = title is None
    try:
        if title is None:
            if any(option is not None for option in (language, year, count, output)):
                errors.print(
                    "Supply a movie title with download options. See subs --help.", style="error"
                )
                return 2
            title, language = ask_for_search()
            section_break(console)
        else:
            title = " ".join(title.split())
            if title in {"", ".", ".."}:
                errors.print("Please enter a movie title.", style="error")
                return 2
            language = language or config.DEFAULT_LANGUAGE

        with console.status("Searching YIFY…") if console.is_interactive else nullcontext():
            movies = yify.search_movies(title)
        if not movies:
            raise DownloadError("No available movies match your entry.")

        if guided:
            show_movies(movies, target=console)
            section_break(console)
            index = ChoicePrompt.ask(
                "Select movie",
                console=console,
                choices=[str(i) for i in range(1, len(movies) + 1)],
                show_choices=False,
            )
            movie = movies[int(index) - 1]
            section_break(console)
        else:
            matches = [movie for movie in movies if movie.matches(title, year=year)]
            if len(matches) != 1:
                if matches:
                    hint = "Add --year or run subs" if year is None else "Run subs"
                    errors.print(f"Multiple movies match. {hint} to choose.", style="error")
                else:
                    query = title if year is None else f"{title} ({year})"
                    errors.print(f"No exact match for {query}. Run subs to choose.", style="error")
                section_break(errors)
                show_movies(matches or movies, target=errors)
                return 2 if matches else 1
            movie = matches[0]

        with console.status("Finding releases…") if console.is_interactive else nullcontext():
            releases = yify.get_releases(movie, language)
        noun = "release" if len(releases) == 1 else "releases"
        details = format_details(
            Text(f"{movie.title} ({movie.year})", style="accent"),
            Text(f"{len(releases)} {language} {noun} available"),
        )
        console.print(details, soft_wrap=not console.is_terminal)
        requested = ask_for_count() if guided else count or config.DEFAULT_COUNT
        section_break(console)
        folder = storage.prepare_folder(movie, language, output=output)
        return download_releases(movie, language, releases, folder, count=requested)
    except (DownloadError, OSError) as exc:
        errors.print(f"Error: {exc}", style="error")
        return 1
    except (KeyboardInterrupt, EOFError):
        errors.print("\nCancelled.", style="warning")
        return 130


def main() -> None:
    """Run the command even when a redirected stream cannot encode a movie title."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, TextIOWrapper) and stream.errors == "strict":
            stream.reconfigure(errors="backslashreplace")
    app(sys.argv[1:])
