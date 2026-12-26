# 📄 Simple terminal-based YIFY subtitles downloader

<div align="center">

![Version](https://img.shields.io/badge/version-1.1.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.11+-brightgreen.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)

</div>

Simple console application written in Python that lets you download subtitles of movies from https://www.yts-subs.com.

I created this back in 2018, because I was tired of opening my browser and looking up https://www.yts-subs.com or https://www.opensubtitles.org just to download subtitles for a movie. Recently, as of 2021, I updated the code and most importantly, the website url (which was previously https://yifysubtitles.com), because one day it suddenly stopped working (and I forgot about it afterwards). The code may have some exceptions, which I didn't take into account, because I didn't want to over-complicate things for a simple app to let me download subtitles. It serves its purpose for me.

---

## 🚀 Usage

From the repository root, run `uv run python subtitles_downloader.py` and follow the prompts to choose a movie, language, and number of subtitles.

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

## 🤝 Contributing

Contributions are welcome! Feel free to:
- Report bugs
- Suggest new features
- Submit pull requests

---

<a name="development-setup"></a>

## 🏗️ Development setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the repository root. The project uses Python 3.13 for development and supports Python 3.11 or newer. The first command creates `.venv` and installs the runtime and development dependencies from `uv.lock`.

```sh
uv sync --locked
uv run python subtitles_downloader.py
```

In VS Code, select the Python interpreter in `.venv`. Run `uv run ruff check` for linting and `uv run mypy` for type checking.

Use `uv add` for runtime dependencies and `uv add --dev` for development tools. After changing runtime dependencies, regenerate the pip requirements from the lockfile.

```sh
uv export --locked --no-dev --no-emit-project --no-hashes --output-file requirements.txt
```

---

## 📜 License

This project is licensed under the [MIT License](LICENSE).

---

<div align="center">

If this tool helped you, consider giving it a ⭐ on [GitHub](https://github.com/CamiloMartinezM/simple_yify_subtitles_downloader)

</div>
