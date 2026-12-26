# 📄 Simple terminal-based YIFY subtitles downloader

<div align="center">

![Version](https://img.shields.io/badge/version-1.1.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.11+-brightgreen.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
[![Tests](https://raw.githubusercontent.com/CamiloMartinezM/simple_yify_subtitles_downloader/badges/tests.svg)](https://github.com/CamiloMartinezM/simple_yify_subtitles_downloader/actions/workflows/ci.yml)
[![Coverage](https://raw.githubusercontent.com/CamiloMartinezM/simple_yify_subtitles_downloader/badges/coverage.svg)](https://github.com/CamiloMartinezM/simple_yify_subtitles_downloader/actions/workflows/ci.yml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

</div>

Simple console application written in Python that lets you download subtitles of movies from https://www.yts-subs.com.

I created this back in 2018, because I was tired of opening my browser and looking up https://www.yts-subs.com or https://www.opensubtitles.org just to download subtitles for a movie. Recently, as of 2021, I updated the code and most importantly, the website url (which was previously https://yifysubtitles.com), because one day it suddenly stopped working (and I forgot about it afterwards). The code may have some exceptions, which I didn't take into account, because I didn't want to over-complicate things for a simple app to let me download subtitles. It serves its purpose for me.

---

## 🚀 Usage

From the repository root, run `uv run python subtitles_downloader.py`. Enter the movie title, choose English (`en`, the default), Spanish (`es`) or German (`de`), then enter the movie index and the number of subtitle releases to download.

Each [release](GLOSSARY.md) can contain several SRT files. The downloader saves them in a movie folder under Downloads, using the next free number for each file. If fewer releases are available than requested, it downloads the available ones. If a download or extraction fails, the CLI keeps the files it saved and exits with a nonzero status.

To run the script without uv, activate a Python 3.11+ virtual environment, run `python -m pip install -r requirements.txt`, then run `python subtitles_downloader.py`.

![Usage demo](demo.gif)

---

## 🔧 Requirements

### Required

- **Python 3.11** or higher
- An internet connection to search for movies and download subtitles

### Dependencies (Installed automatically)

- `beautifulsoup4` - For HTML parsing
- `requests` - For fetching movie pages and downloading subtitle archives
- `prettytable` - For displaying search results in a table
- `colorama` - For colored terminal output

---

<a name="development-setup"></a>

## 🏗️ Development setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the repository root. The project uses Python 3.13 for development and supports Python 3.11 or newer. The first command creates `.venv` and installs the runtime and development dependencies from `uv.lock`.

```sh
uv sync --locked
uv run python subtitles_downloader.py
```

Open the repository root in VS Code after running `uv sync --locked`. Pylance and Pyright use the strict settings in `pyproject.toml`.

If imports stay unresolved or Ruff or mypy reports `spawn .../.venv EACCES`, run **Python: Select Interpreter** from the Command Palette. Select the executable `.venv/bin/python` on Linux and macOS or `.venv\Scripts\python.exe` on Windows. Run **Developer: Reload Window** to restart the extensions.

Use `uv add` for runtime dependencies and `uv add --dev` for development tools. After changing runtime dependencies, regenerate the pip requirements from the lockfile.

```sh
uv export --locked --no-dev --no-emit-project --no-hashes --output-file requirements.txt
```

### Offline checks

Run `uv run pytest` for the offline suite. It drives the interactive prompts using local HTML and generated ZIP archives. Tests write to temporary directories and block network connections with pytest-socket. They cannot detect a change to the live website until the fixtures reflect it.

Run the full set of local checks with the development environment installed.

```sh
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pyright
uv run python -m py_compile subtitles_downloader.py give_console_width.py
uv run coverage run -m pytest
uv run coverage report
```

[CI](.github/workflows/ci.yml) runs on pushes to `dev` and `master`, pull requests and manual dispatch. It tests Python 3.11, 3.13 and the latest stable Python 3 on Linux, Windows and macOS. Combined line and branch coverage of the two scripts must reach 90%.

Successful pushes to `master` update the test and coverage badges on the `badges` branch. The test count comes from the Linux Python 3.13 run so each test counts once. Coverage combines all platforms and versions.

---

## 🤝 Contributing

Contributions are welcome! Feel free to:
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
