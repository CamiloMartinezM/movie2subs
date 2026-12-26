"""Exercise both modes through Cyclopts, Rich and the real download flow."""

from __future__ import annotations

import io
import re
import runpy
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Never

import pytest
from rich.console import Console

from subtitles_downloader import cli, config

from .helpers import (
    FIRST,
    FIXTURES,
    FOLDER,
    MOVIE,
    SEARCH,
    SECOND,
    SITE,
    SRT,
    Pages,
    guided,
    run_cli,
)


def test_remake_selection(tmp_path: Path) -> None:
    """Selecting the older film must use its own IMDb URL and output year."""
    result = guided("Dune", "en", "2", "1")
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT
    assert result == 0


def test_input_validation(tmp_path: Path) -> None:
    """Accept the advertised English default and reject invalid indexes and counts."""
    assert guided("Dune", "", "0", "3", "two", "2", "-1", "no", "1") == 0
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT


def test_failed_release(pages: Pages, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Keep the saved subtitle and report the failed download without claiming success."""
    pages[SECOND] = 404
    assert guided("Dune", "en", "2", "2") == 1
    output = capsys.readouterr()
    assert "404" in output.err
    assert "Files saved: 1" in output.out
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT


def test_startup_interrupt(
    pages: Pages, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Exit at the first prompt without requesting a page."""
    pages.clear()

    def interrupt(prompt: str = "") -> Never:
        """Simulate Ctrl+C at the first prompt.

        Returns:
            Never: The prompt always raises KeyboardInterrupt.
        """
        print(prompt)
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupt)
    assert run_cli() == 130
    output = capsys.readouterr()
    assert "Movie title" in output.out
    assert "Cancelled" in output.err


def test_prompt_order_and_retries(capsys: pytest.CaptureFixture[str]) -> None:
    """Keep the original prompt order through invalid title and language retries."""
    assert guided("  ", "Dune", "unknown", "en", "2", "1") == 0
    output = capsys.readouterr().out
    prompts = [
        "Movie title",
        "Language",
        "IMDb",
        "Select movie",
        "releases available",
        "Number of releases",
    ]
    positions = [output.index(prompt) for prompt in prompts]
    assert positions == sorted(positions)


@pytest.mark.parametrize(("code", "language"), [("es", "Spanish"), ("de", "German")])
def test_other_languages(pages: Pages, tmp_path: Path, code: str, language: str) -> None:
    """Select the matching language and apply its established folder and file names."""
    movie = (FIXTURES / "movie.html").read_bytes()
    pages[MOVIE] = movie.replace(b"Spanish", language.encode())
    pages[SITE + "/subtitles/dune-es"] = pages.pop(FIRST)
    assert guided("Dune", code, "2", "1") == 0
    folder = tmp_path / f"{language} subtitles for Dune (1984)"
    assert (folder / f"Subtitle1_{code}_Dune(1984).srt").read_bytes() == SRT


def test_guided_defaults(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Accept English and one release with Enter and return without a final pause."""
    assert guided("Dune", "", "2", "") == 0
    output = capsys.readouterr().out
    assert "2 English" in output
    assert "quit" not in output.lower()
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT


@pytest.mark.parametrize("language", ["--language", "--lang", "-l"])
def test_direct_options(language: str, pages: Pages, tmp_path: Path) -> None:
    """Use mixed-case language codes and write to the exact requested directory."""
    pages[SITE + "/subtitles/dune-es"] = pages.pop(FIRST)
    folder = tmp_path / "my movies" / "Dune"
    assert run_cli("Dune", "-y", "1984", language, "eS", "-c", "1", "-o", str(folder)) == 0
    assert (folder / "Subtitle1_es_Dune(1984).srt").read_bytes() == SRT


def test_direct_defaults(pages: Pages, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Choose one exact match among partial titles without prompting."""
    pages[SITE + "/search/dUnE"] = (
        (FIXTURES / "search.html").read_bytes().replace(b">Dune</h3>", b">Dune: Part Two</h3>", 1)
    )
    assert run_cli("   dUnE  ") == 0
    assert (tmp_path / FOLDER / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT
    output = capsys.readouterr()
    assert "Files saved: 1" in output.out
    assert "Select movie" not in output.out
    assert "\x1b" not in output.out
    assert "\n\n" not in output.out
    assert not output.err


@pytest.mark.parametrize(
    ("arguments", "status", "message"),
    [
        (["Dune"], 2, "--year"),
        (["Dune", "--year", "1995"], 1, "1995"),
        (["Dun"], 1, "exact"),
    ],
)
def test_refine_search(
    pages: Pages,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    status: int,
    message: str,
) -> None:
    """Show candidates for incomplete or ambiguous input without visiting movie pages."""
    pages[SITE + "/search/Dun"] = pages[SEARCH]
    del pages[MOVIE]
    assert run_cli(*arguments) == status
    output = capsys.readouterr()
    assert not output.out
    assert message in output.err
    assert "1984" in output.err and "2021" in output.err
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "arguments",
    [
        ["--lang", "en"],
        ["--count", "1"],
        ["--year", "1984"],
        ["--output", "."],
        [" "],
        [".."],
        ["Dune", "-l", "xx"],
        ["Dune", "-c", "0"],
        ["Dune", "--count", "many"],
        ["Dune", "-y", "21"],
        ["Dune", "--year", "01984"],
        ["Dune", "--year", "not-a-year"],
        ["--lang", "null"],
        ["--count", "none"],
        ["--year", "null"],
        ["Dune", "-y", "1983.8"],
        ["Dune", "-y", "0x7c0"],
        ["Dune", "--count", "1.9"],
        ["Dune", "-o", ""],
        ["--unknown"],
    ],
)
def test_invalid_arguments(
    pages: Pages,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject invalid or incomplete direct commands before making any request."""
    monkeypatch.chdir(tmp_path)
    pages.clear()
    assert run_cli(*arguments) == 2
    error = capsys.readouterr().err
    assert error and "╭" not in error


@pytest.mark.parametrize("flag", ["--help", "-h", "--version", "-V"])
def test_command_information(flag: str, pages: Pages, capsys: pytest.CaptureFixture[str]) -> None:
    """Help and version work without a title, input or network access."""
    pages.clear()
    assert run_cli(flag) == 0
    output = capsys.readouterr()
    assert not output.err
    if flag in {"--help", "-h"}:
        for option in ("--lang", "--count", "--year", "--output", "--install-completion"):
            assert option in output.out
    else:
        assert output.out.strip() == version("simple-yify-subtitles-downloader")


def test_module_entrypoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the module as a script and keep its download in a temporary directory."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["subs", "Dune", "--year", "1984", "--output", "."])
    existing = tmp_path / "Subtitle1_en_Dune(1984).srt"
    existing.write_bytes(b"keep")
    with pytest.raises(SystemExit) as result:
        runpy.run_module("subtitles_downloader", run_name="__main__")
    assert result.value.code == 0
    assert existing.read_bytes() == b"keep"
    assert (tmp_path / "Subtitle2_en_Dune(1984).srt").read_bytes() == SRT


def test_completion_is_opt_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Generate Bash completion without changing a user's shell profile."""
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    rc = tmp_path / ".bashrc"
    rc.write_bytes(b"# keep my settings\n")
    assert run_cli("--help") == 0
    assert list(tmp_path.iterdir()) == [rc]
    assert run_cli("--install-completion", "--shell", "bash") == 0
    (script,) = (p for p in tmp_path.rglob("*") if p.is_file() and p != rc)
    assert "--language" in script.read_text(encoding="utf-8")
    assert rc.read_bytes() == b"# keep my settings\n"


@pytest.mark.parametrize("width", [32, 80])
def test_guided_spacing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, width: int) -> None:
    """Keep inputs, results, selection, release count and outcome visually separate."""
    stream = io.StringIO()
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    console = Console(
        file=stream,
        width=width,
        height=30,
        force_terminal=True,
        force_interactive=False,
        color_system=None,
        theme=config.THEME,
        markup=False,
        highlight=False,
    )
    monkeypatch.setattr(cli, "console", console)
    answers = iter(["Dune", "en", "2", "1"])

    def reply() -> str:
        """Echo the user's line as a terminal would.

        Returns:
            str: The next scripted answer without its trailing newline.
        """
        answer = next(answers)
        console.print(answer)
        return answer

    monkeypatch.setattr("builtins.input", reply)
    assert run_cli() == 0
    sections = stream.getvalue().strip().split("\n\n")
    assert len(sections) == 6
    assert config.TITLE in sections[0]
    assert "Movie title" in sections[1] and "Language" in sections[1]
    assert "IMDb" in sections[2] and "1984" in sections[2]
    assert "Select movie" in sections[3]
    assert "Dune (1984)" in sections[4] and "Number of releases" in sections[4]
    assert "1 file saved" in sections[5]
    destination = Path("~") / FOLDER
    if width == 32:
        assert "Dune (1984)\n2 English releases available" in sections[4]
        assert "1 requested\n1 downloaded\n1 file saved" in sections[5]
        assert f"Saved to\n{destination}" in sections[5]
    else:
        assert f"Saved to {destination}" in sections[5]


@pytest.mark.parametrize("columns", [32, 68])
def test_terminal_output(monkeypatch: pytest.MonkeyPatch, pages: Pages, columns: int) -> None:
    """Display long literal titles, useful results and progress on colorless terminals."""
    stream = io.StringIO()
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("TERM", "xterm-256color")
    console = Console(
        file=stream,
        width=columns,
        force_terminal=True,
        force_interactive=True,
        theme=config.THEME,
        markup=False,
        highlight=False,
    )
    monkeypatch.setattr(cli, "console", console)
    title = b"[red] A Very Long Title " * 3
    pages[SEARCH] = (
        (FIXTURES / "search.html").read_bytes().replace(b">Dune</h3>", b">" + title + b"</h3>", 1)
    )
    assert guided("Dune", "EN", "2", "") == 0
    output = stream.getvalue()
    assert "[red]" in output
    assert "1984" in output and "2021" in output
    assert "IMDb" in output
    assert "Saved to" in output
    # NO_COLOR may retain emphasis and cursor movements, but no foreground colors.
    assert not re.search(r"\x1b\[(?:[0-9]+;)*(?:3[0-8]|9[0-7])(?:;\d+)*m", output)


def test_same_year_remakes(pages: Pages, capsys: pytest.CaptureFixture[str]) -> None:
    """Two IMDb IDs can still be ambiguous after filtering by release year."""
    pages[SEARCH] = (FIXTURES / "search.html").read_bytes().replace(b"2021", b"1984")
    assert run_cli("Dune", "-y", "1984") == 2
    error = capsys.readouterr().err.lower()
    assert "run subs" in error and "--year" not in error


def test_direct_partial_results(
    pages: Pages, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A broken first release leaves later successful files and a failing exit status."""
    pages[SECOND] = pages[FIRST]
    pages[FIRST] = 404
    assert run_cli("Dune", "--year", "1984", "--count", "2", "--output", str(tmp_path)) == 1
    output = capsys.readouterr()
    assert "404" in output.err
    assert "Files saved: 1" in output.out
    assert (tmp_path / "Subtitle1_en_Dune(1984).srt").read_bytes() == SRT


def test_prompt_feedback_on_stderr(capsys: pytest.CaptureFixture[str]) -> None:
    """Keep retry messages separate from the requested results."""
    assert guided("Dune", "unknown", "en", "0", "2", "none", "1") == 0
    output = capsys.readouterr()
    assert "Please" not in output.out
    assert output.err


def test_redirected_title_encoding(
    pages: Pages, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Save Unicode titles even when a redirected legacy terminal cannot display them."""
    title = "砂丘"
    pages[SITE + "/search/%E7%A0%82%E4%B8%98"] = (
        (FIXTURES / "search.html").read_bytes().replace(b"Dune", title.encode())
    )
    monkeypatch.setattr(sys, "argv", ["subs", title, "-y", "1984", "-o", str(tmp_path)])
    with io.TextIOWrapper(io.BytesIO(), encoding="cp1252") as stream:
        monkeypatch.setattr(sys, "stdout", stream)
        with pytest.raises(SystemExit) as result:
            cli.main()
    assert result.value.code == 0
    assert (tmp_path / f"Subtitle1_en_{title}(1984).srt").read_bytes() == SRT
