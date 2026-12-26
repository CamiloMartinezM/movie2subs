# 📄 Simple terminal-based YIFY subtitles downloader

<div align="center">

![Version](https://img.shields.io/badge/version-2.0.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.11+-brightgreen.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
[![Tests](https://raw.githubusercontent.com/CamiloMartinezM/simple_yify_subtitles_downloader/badges/tests.svg)](https://github.com/CamiloMartinezM/simple_yify_subtitles_downloader/actions/workflows/ci.yml)
[![Coverage](https://raw.githubusercontent.com/CamiloMartinezM/simple_yify_subtitles_downloader/badges/coverage.svg)](https://github.com/CamiloMartinezM/simple_yify_subtitles_downloader/actions/workflows/ci.yml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

</div>

Download movie subtitles from [YIFY](https://www.yts-subs.com) in a guided terminal session or with a single command.

```sh
subs "Dune" --year 1984 --lang es
```

I built this in 2018 because I was tired of opening a browser every time I needed subtitles. In 2021 I updated it when YIFY changed domains. The goal is still the same — get subtitles for a movie in a few keystrokes.

## Installation

From a checkout of this repository, install the command with [uv](https://docs.astral.sh/uv/getting-started/installation/).

```sh
uv tool install .
subs --help
```

You can now run `subs` from any directory. If uv reports that its executable directory is missing from your PATH, follow its setup instructions and reopen your terminal.

With pip, activate a Python 3.11+ virtual environment and run `python -m pip install .` from the repository root. Both `subs` and `python -m subtitles_downloader` work in that environment.

**Upgrading from 1.x?** Replace `python subtitles_downloader.py` with `subs`. For development, run `uv run subs`. If Python still reports the old version, move the generated `simple_yify_subtitles_downloader.egg-info` directory out of the repository root and run `uv sync --locked` again.

## 🚀 Usage

### Guided search

Run `subs` with no arguments. Enter all or part of the title, choose a subtitle language and select the movie by number. Check the release year when two results share a title. The downloader shows how many releases are available before asking how many to save. Press Enter to accept English and one release.

![A guided search for Dune, selecting the 1984 film and saving two English subtitle files](demo.gif)

### Direct download

```sh
subs "Inception"
subs "Dune" -y 1984 -l es
subs "The Matrix" --language de --count 3 --output .
```

Providing a title [never opens a prompt](docs/adr/0001-direct-commands-never-prompt.md). The full title must match, ignoring case and extra whitespace. If several movies match, add `--year`. For partial titles or two movies with the same title and year, run `subs` and select the movie yourself.

| Option | Meaning | Default |
| --- | --- | --- |
| `-l`, `--lang`, `--language` | English (`en`), Spanish (`es`) or German (`de`) | `en` |
| `-y`, `--year` | Four-digit release year | Any year |
| `-c`, `--count` | Number of subtitle releases to request | `1` |
| `-o`, `--output` | Exact destination directory, created if needed | A movie folder in your system’s Downloads directory |
| `-h`, `--help` | Show options and examples | |
| `-V`, `--version` | Print the installed version | |

### Files and results

By default, the downloader uses your system’s Downloads folder. On Linux it follows the XDG setting, so a desktop configured for `~/Descargas` saves files there. If no folder is configured on Linux, it uses `~/Downloads`.

One [subtitle release](GLOSSARY.md#language) can contain multiple SRT files. The first English file for Dune (1984) goes in `English subtitles for Dune (1984)/Subtitle1_en_Dune(1984).srt` under that folder. With `-o .` it goes directly into the current directory. Existing files are preserved by using the next free number.

The downloader takes distinct releases in site order. If fewer are available than requested, it warns you and downloads those available. A failed release leaves successful files in place. The summary counts requested releases, downloaded archives and saved files separately.

| Exit status | Meaning |
| --- | --- |
| `0` | Success, including a shortfall if every available requested release succeeded |
| `1` | No matching movie or language, request failure, invalid archive or filesystem error |
| `2` | Invalid arguments or multiple exact movie matches |
| `130` | Cancelled with Ctrl+C or input ended during a prompt |

Results go to stdout. Warnings and errors go to stderr. Redirected output skips animations. Set `NO_COLOR=1` to disable colors.

### Optional shell completion

With `subs` on your PATH, run `subs --install-completion`. Use `--shell bash`, `--shell zsh`, `--shell fish` or `--shell powershell` to override detection. This writes a completion script and prints its path. Your shell profile stays unchanged.

Bash with bash-completion and Fish can load the script automatically. For Zsh, include the printed directory in `fpath` before running `compinit`. In PowerShell, dot-source the printed script. See [Cyclopts shell completion](https://cyclopts.readthedocs.io/en/latest/shell_completion.html) for details.

## 🔧 Requirements

### Required

- **Python 3.11** or higher
- An internet connection to search for movies and download subtitles

### Dependencies (Installed automatically)

- [`beautifulsoup4`](https://code.launchpad.net/beautifulsoup) — Parses movie and subtitle pages.
- [`cyclopts`](https://github.com/BrianPugh/cyclopts) — Parses command-line arguments and generates shell completions.
- [`platformdirs`](https://github.com/tox-dev/platformdirs) — Locates your system’s Downloads folder.
- [`requests`](https://github.com/psf/requests) — Fetches pages and downloads subtitle archives.
- [`rich`](https://github.com/Textualize/rich) — Displays prompts, search results and download progress.

---

<a name="development-setup"></a>

## 🏗️ Development setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the repository root. The project uses Python 3.13 for development and supports Python 3.11 or newer. The first command creates `.venv` and installs the runtime and development dependencies from `uv.lock`.

```sh
uv sync --locked
uv run subs
```

Open the repository root in VS Code after running `uv sync --locked`. Pylance and Pyright use the strict settings in `pyproject.toml`.

If imports stay unresolved or Ruff or mypy reports `spawn .../.venv EACCES`, run **Python: Select Interpreter** from the Command Palette. Select the executable `.venv/bin/python` on Linux and macOS or `.venv\Scripts\python.exe` on Windows. Run **Developer: Reload Window** to restart the extensions.

Use `uv add` for runtime dependencies and `uv add --dev` for development tools. Commit `pyproject.toml` and `uv.lock` together. The package lives in [`src/subtitles_downloader`](src/subtitles_downloader/).

### Offline checks

Run `uv run pytest` for the offline suite. It runs guided and direct downloads using local HTML and generated ZIP archives. Tests write to temporary directories and block network connections with pytest-socket. They cannot detect a change to the live website until the fixtures reflect it.

Run the full set of local checks with the development environment installed.

```sh
uv run ruff check
uv run ruff format --check
uv run mypy
uv run mypy --platform win32
uv run pyright
uv run pyright --pythonplatform Windows
uv run python -m compileall -q src tests
uv run coverage run -m pytest
uv run coverage report
```

[CI](.github/workflows/ci.yml) runs on pushes to `dev` and `master`, pull requests and manual dispatch. It tests Python 3.11, 3.13 and the latest stable Python 3 on Linux, Windows and macOS. CI also checks both installed commands outside the checkout. Combined line and branch coverage of the package must reach 90%.

Successful pushes to `master` update the test and coverage badges on the `badges` branch. The test count comes from the Linux Python 3.13 run so each test counts once. Coverage combines all platforms and versions.

---

## 🤝 Contributing

Contributions are welcome!

- Report bugs
- Suggest new features
- Submit pull requests

---

## 📜 License

This project is licensed under the [MIT License](LICENSE).

---

<div align="center">

If this tool helped you, consider giving it a ⭐ on [GitHub](https://github.com/CamiloMartinezM/simple_yify_subtitles_downloader)

</div>
