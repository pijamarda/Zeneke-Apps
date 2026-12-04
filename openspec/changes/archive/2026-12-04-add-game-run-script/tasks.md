# Tasks

## 1. Config and selection

- [x] 1.1 Add `games/runner.py` with `runs.toml` loading: `[defaults]` merging, required `model`/`slug`, slug validation reusing the rule in `games/library.py`, duplicate vendor+slug detection, unsupported runner rejection. Verify with unit tests in `games/tests.py` for each invalid case and the inheritance scenario.
- [x] 1.2 Add run selection (`--batch`, repeatable `--only`, skip when `index.html` exists, `--force`). Verify with unit tests for the batch, only, resume and force scenarios.
- [x] 1.3 Add `src/app/games/library/arkanoid/runs.toml` with the Claude models from the exploration, re-checked against Anthropic's current model list, split into batches. Verify that it loads with the 1.1 loader in a test, and that `/games/arkanoid/` still renders (existing tests pass).

## 2. Claude runner

- [x] 2.1 On a machine with Claude Code signed in, check each flag and env var from design.md against `claude --help` and one trivial `-p` run. Confirm that the init event lists only Read, Write and Edit, no MCP servers, and no CLAUDE.md, and that a Write to `./index.html` is allowed under `dontAsk`. Record the findings, and any flag changes, in design.md.
- [x] 2.2 Implement the claude runner: build the argument list and environment (no shell), start it in the temp folder with the prompt on stdin and a timeout that kills the process group, and save the stream-json log under `src/app/games/run-logs/`. Verify with a test that swaps in a fake `claude` script (via a configurable executable path) and checks the arguments, cwd, stdin and env it received.
- [x] 2.3 Parse the log into tool calls, final reply text, measurements (`duration_api_ms`, `output_tokens`, `num_turns`, `total_cost_usd`, served model) and error state. Verify with tests on recorded sample logs: success, `is_error`, missing result event.
- [x] 2.4 Add `src/app/games/run-logs/` to `.gitignore` and verify with `git check-ignore`.

## 3. Isolation audit

- [x] 3.1 Refuse to run if the temp folder resolves inside the repo. Verify with a unit test.
- [x] 3.2 Implement the audit: allowed tool names only; every path-like input resolved (with `..` and symlinks) inside the temp folder; refused calls still count; init event must show only the allowed tools and no MCP servers. Verify with tests for a clean log, an absolute outside path, a `../` path, a symlink escape, a refused Read outside the folder, a Bash call and an unexpected MCP server.

## 4. Saving results

- [x] 4.1 Pick the game file: the agent's `index.html`, or else exactly one complete HTML document from the final reply (`delivery = "reply"`), or else fail. Record the other files in the temp folder as `extra_files`. Verify with tests for each case.
- [x] 4.2 Write `index.html` and `meta.toml` atomically into `library/<game>/<vendor>/<slug>/` with the spec's fields (and no `outcome`/`rules_met`/`note`). Warn when the served model differs. Verify with tests that `meta.toml` parses, the gallery lists the result with an unknown outcome, and a failed forced rerun leaves the old files untouched.

## 5. Command and docs

- [x] 5.1 Add the `run_game_models` management command: game argument, `--batch`, `--only`, `--force`, `--list`. Run the selected runs in order, stop the batch on a runner error, timeout or contaminated run, delete clean temp folders, print the summary, and exit non-zero on any failure. Verify with command tests using the fake runner: mixed batch summary, stop-on-error, `--list` runs nothing, unknown game errors.
- [x] 5.2 Add a "Generate results with the command" section to `src/app/games/library/README.md`: `runs.toml` format, the commands (written to work in fish as well as bash), what isolation does, where logs go, and that `outcome`/`rules_met`/`note` are still filled in by hand. Verify the documented `--list` command runs as written from `src/app`.
- [x] 5.3 Run the full test suite (`uv run --project .. python manage.py test` from `src/app`) and verify that it passes.

## 6. Real run on Fer's machine

- [x] 6.1 With Fer, run `--list` and then one cheap model (e.g. Haiku 5.5) for Arkanoid on Fer's machine. Verify that the result is saved with measurements, the audit passes, the temp folder is gone, the log is kept, and the game plays at `/games/arkanoid/` locally.

## Workflow follow-up

- Fer reviews the generated results, fills in `outcome`/`rules_met`/`note`, and commits them.
- Archive the change after it merges (openspec-only PR, no deploy).
