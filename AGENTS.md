# selektor

TUI tool (curses) that applies regex patterns from a user config to piped/file input and lets you yank, return, or open matches. Managed with `uv`; no runtime dependencies.

## Commands

- `uv run pytest` — run tests. Single file/test: `uv run pytest tests/test_cli.py -k name`
- `uv run ruff check src tests` and `uv run ruff format src tests` — lint/format (pre-commit runs these via local hooks)
- `uv run selektor [file|-] config.py` — run the app; requires a controlling terminal when piping input
- `uv run ty` / `uv run mypy` — type checkers available in the dev group

## Layout

- `src/selektor/` — the package. Entry point: script `selektor` → `selektor:main` → `cli.main` → `app.run`. `terminal.py` holds the curses state machine; `matching.py` the match rules; `app.py` orchestration and clipboard.
- `tests/` — pytest suite. `tests/cli_config.py` and root `config.py` are *user config fixtures* defining a `match` dict, not application code. Don't import app code from them.
- `utils/` — scratch dev scripts (e.g. curses color testing), not part of the package or tests.

## Gotchas

- CLI tests use `pty.fork()` and are skipped without a Unix terminal (`/dev/tty`); run the suite from a real terminal, not a non-tty CI pipe.
- Clipboard copy shells out to `pbcopy` (macOS) or `wl-copy`/`xclip`/`xsel` (Linux) — the utility must exist or copy actions fail.
- User config files must define a `match` dict; all entries are enabled and browsed in input order.
- Build backend is `uv_build` with the default src layout; keep package code under `src/selektor/`.
