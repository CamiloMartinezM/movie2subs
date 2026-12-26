# AGENTS.md

`src/movie2subs/` contains the CLI. Both `subs` and `python -m movie2subs` use the Cyclopts app in `cli.py`. Rich handles prompts and output. `yify.py` calls site2md for HTML pages and downloads ZIP files. `extractors.py` interprets YIFY markup, and `storage.py` validates archives and saves subtitle files.

## Scope and safety

- Keep explanations, diagnoses, and reviews read-only unless changes are requested. Preserve unrelated edits. Confirm destructive actions or external writes unless already authorized.
- Before writing or reviewing Python code or tests, read [CODING_STANDARDS.md](CODING_STANDARDS.md). Check the relevant [README](README.md) sections, code, and tests. Investigate discrepancies before assuming which behavior is intended.
- Update the README when usage or dependencies change. In both instruction files, keep each paragraph and list item on one source line for editor wrapping.
- Never test in the user's Downloads folder. Redirect `storage.get_download_path()` and any explicit output paths to a fresh temporary directory. Keep tests offline and isolate the home directory when testing completion installation.

## Running the CLI

From the repo root, run `uv sync --locked` to set up the development environment and `uv run subs` to launch the CLI. Use `uv run` for Python, Ruff, and mypy. Keep site2md pinned to its public GitHub release in `pyproject.toml`. Follow [Updating dependencies](README.md#updating-dependencies) to regenerate `uv.lock` and `requirements.txt`.

## Verification

Review the changes against the applicable standards. Check documentation links and commands. For Python changes, run the [required Ruff and mypy checks](CODING_STANDARDS.md#linting-and-type-checking), `uv run pyright`, `uv run python -m compileall -q src tests`, and the relevant tests. Cover gaps with offline checks suited to the change.

- **Startup** — Confirm the movie prompt appears and Ctrl+C exits before the first site request.
- **Selection** — Use local HTML to check the chosen movie and language in both modes. Direct commands must never prompt or guess between matches.
- **Extraction and cleanup** — Use a small ZIP. Check subtitle names and bytes and confirm unrelated files survive.

If blocked, try another check for the same behavior and complete independent work. Report results and remaining gaps. Only claim a live download after verifying files from a live request.

## Git workflow

- Unless the user specifies otherwise, base new `feature/<topic>` or `fix/<topic>` branches on `master`. Reference the relevant issue in the commit message or pull request.
- When asked to merge locally, use `git merge --no-ff <branch>` on `master`. Push or open a pull request only when requested.

## Agent skills

### Issue tracker

Track issues and specs in GitHub Issues. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default triage labels. See `docs/agents/triage-labels.md`.

### Domain docs

The downloader uses a single-context layout with `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.
