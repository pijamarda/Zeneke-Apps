# Tasks

## 1. Browser setup

- [x] 1.1 Add `ensure_browser(install=...)` to `games/browser_checks.py`: return no problem when Chromium launches; when Playwright reports a missing executable, run `<python> -m playwright install chromium` once and launch again; return the install hint when Playwright is not importable or the browser still fails; verify with unit tests that mock the launch and the install
- [x] 1.2 Call it at the start of `evaluate_game_results` (full and `--screenshots-only`), print a line before installing, and raise a `CommandError` naming the install commands when it fails; add `--no-browser`, which skips the check and passes the browser checks as skipped; verify with command tests that a failed setup writes no `evaluation.toml` and runs no judge, and that `--no-browser` evaluates as before
- [x] 1.3 Update the one-time setup and `--no-browser` in `src/app/games/library/README.md`; verify the commands run as written in fish

## 2. Integration check

- [ ] 2.1 Run the whole games test suite with the browser available; verify it passes
