# Coding standards

Apply these standards to the Python code and tests you change or review. Leave unrelated code alone.

## Design and compatibility

- Keep the CLI straightforward, with shallow nesting and shared defaults in `config.py`. Prefer plain functions and use classes when they make the code easier to follow. Keep one-use logic inline unless extracting it clarifies a decision, removes duplication, or improves correctness or performance.
- Give each function one job. Keep parsing, movie and language selection, and filename decisions separate from prompts, HTTP requests, and disk access where practical.
- Prefer the standard library and existing dependencies. Explain what gap a new dependency fills.
- For changes to signatures, return values, prompts, or output formats, find and check every consumer. Include the code that reads, renames, and removes files when changing a naming convention. Rename unreleased interfaces directly without compatibility aliases.

## Python conventions

- In new or substantially changed modules, start with the docstring, future imports, then standard-library, third-party, and local imports. Keep platform-specific imports in their platform branches.
- Order the remaining definitions as applicable. Put `__all__`, the module logger, constants, types, and custom exceptions before public classes and functions. Follow with private helpers, `main()`, and the `if __name__ == "__main__":` guard. Move dependencies earlier when needed at definition time.
- Within classes, put class attributes and construction first, then static methods, properties, public methods, and internals. Keep special methods near the behavior they support.
- Name booleans as predicates and constants in `UPPER_SNAKE_CASE`. Use one leading underscore for private helpers and two only for intentional name mangling. Reserve dunder methods for Python protocols.
- Annotate every function signature and any module variable whose type is unclear. Prefer precise types over `Any`. Make optional flags and limits keyword-only in new interfaces.
- Document modules and public classes. Give every function, including private and nested helpers, a Google-style docstring. Start with one imperative sentence. Include `Args:` and `Raises:` where applicable.
- For functions that return a value, start the `Returns:` entry with the exact return annotation followed by a colon and a description, e.g. `list[str | None]: Release URLs in site order.` This lets Pylance display the type in hovers.
- Comment on non-obvious decisions.

## Linting and type checking

Every new or modified Python file, including tests, must pass both Ruff linting and mypy type checking. From the repository root, run `ruff check <files>` and `mypy <files>` with all new and modified Python paths. The change is complete only when both commands exit successfully.

Fix lint and type errors at the source. Avoid `# noqa` and reserve `# type: ignore[code]` for external typing gaps or deliberately invalid test inputs.

## Downloads and file safety

- Validate inputs before requests and the destination before downloading archives. Set timeouts and response size limits, check HTTP status, and respect the site's access restrictions.
- Treat remote HTML, links, filenames, and ZIP members as untrusted. Handle missing elements and unexpected content. Never execute downloads. Check that each extracted path stays inside the destination and limit the total uncompressed size.
- Use `pathlib.Path` for new path handling and account for Windows and POSIX filenames. Use context managers for files, archives, and temporary directories. Write generated text as UTF-8. Preserve subtitle bytes unless conversion is requested.
- Write to a temporary file in the destination directory. When replacement is intended, publish the completed file with `os.replace` or `Path.replace`. During cleanup, remove only paths that are in the expected location and were created by this run.

## Errors and partial results

- Catch only exceptions you can handle. Identify the failed operation, URL, or path without exposing secrets in messages or logs. Exit with a nonzero status on failure. Let unexpected exceptions propagate.
- Propagate worker failures to the caller. A finished thread alone cannot establish that an archive was saved. Count requested subtitles, completed downloads, and extracted files separately. Verify each claimed result and report partial success accurately.

## Tests

- Match coverage to risk. Assert observable results such as the chosen movie, subtitle language, output names, bytes, and error messages. Avoid assertions about incidental calls or static configuration.
- Start bug fixes with a regression test. Confirm it fails for the reported reason and passes with the fix. Derive expected results independently of the implementation.
- Keep tests offline with hand-written HTML, locally generated ZIP files, and temporary directories for all filesystem changes. If a test fakes archive or filesystem operations, also test that behavior with real files in a temporary directory.
- For cleanup changes, exercise a failure path with a pre-existing file in the destination and assert that its contents survive.
