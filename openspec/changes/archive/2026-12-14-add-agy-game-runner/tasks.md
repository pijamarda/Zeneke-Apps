# Tasks

## 1. Runner

- [x] 1.1 Generalise the runner registry: each runner builds argv, env and stdin, and names its allowed tools, path extraction, whether init tools are checked, and whether it caps output tokens. Claude behaviour unchanged (existing tests pass).
- [x] 1.2 Add the `agy` command line (decision 1-2) and stream-json parser with stats (decision 5). Verify with unit tests on sample events.
- [x] 1.3 Extend the audit with denied actions and the conversation notes folder (decisions 3-4). Verify with tests: clean run, outside path, `../`, run_command, denied action, notes folder allowed, other conversation's folder refused.
- [x] 1.4 Add the preflight warning (decision 7) with a test using a fake home.

## 2. Command and config

- [x] 2.1 `--agy-bin` / `$GAMES_AGY_BIN`; mixed claude + agy batch works. Verify with a command test using a fake `agy` script: result saved under `google/`, meta fields, prompt passed as argument.
- [x] 2.2 Add a `google` batch to arkanoid and pacman `runs.toml`. Verify they load.
- [x] 2.3 Update the library README (fish-safe commands).
- [x] 2.4 Run the full test suite.

## 3. Verification on Fer's machine

- [x] 3.1 `agy models` to confirm slugs; `python manage.py run_game_models arkanoid --batch google` once; read the log under `src/app/games/run-logs/` and record findings here.

  Done 2026-12-14 on Fer's machine: ids confirmed with `agy models`; findings (refused command ends the turn, real tool names `write_file`/`read_file`, conversation memory leak fixed with a per-run HOME) recorded in design.md. Fixed in PRs #32, #33, #35, #36.
