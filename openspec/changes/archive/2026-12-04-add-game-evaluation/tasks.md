# Tasks

All test commands run from `src/app`: `uv run --project .. python manage.py test games`.

## 1. Runner: record model failures and continue

- [x] 1.1 In `games/runner.py`, add `classify_failure()`, which returns `output_limit`, `timeout`, `no_html` or `None` (infrastructure) per design decision 1. Use it in `execute` so that only infrastructure errors and contamination set `stop_batch`. Verify with unit tests in `tests_runner.py`: the Haiku 5.5 error text maps to `output_limit`, and "usage limit", "authentication" and an unknown text map to `None`
- [x] 1.2 Write a failure record for model failures: `meta.toml` with the measurement fields plus `outcome = "broken"`, `failure` and `failure_detail`, written atomically, with no `index.html`. Add a new `BROKEN` outcome status. Verify with a fake-claude `CommandTests` case: a run that ends in the output-limit error leaves a parseable `meta.toml` with those fields, and the next run in the batch still starts
- [x] 1.3 Change `RunSpec.has_result` to also count a `meta.toml` with `failure`, and apply the `--force` replacement rules from design decision 2 (a model failure replaces only a failure record, never a game). Verify with tests: a rerun without `--force` skips a recorded failure, and a forced rerun that fails leaves an existing game untouched
- [x] 1.4 Update `run_game_models`: the `--list` state shows "broken" for failure records, the summary prints "broken" lines with their reason, tokens and log, and the exit code is non-zero only for infrastructure failures or contamination. Verify with the mixed-batch and broken-batch tests from the `game-generation-runs` delta spec
- [x] 1.5 Set `max_output_tokens = 128000` in `pacman/runs.toml` `[defaults]`, and update `library/README.md` ("Generate results with the command") to explain failure records, the new exit code and that each game sets its own limit. Verify that `run_game_models pacman --list` still loads, and that the README commands work as written in fish

## 2. Gallery: failure records and automatic values

- [x] 2.1 In `games/library.py`, load folders without `index.html` when `meta.toml` has `failure`, and add the `failure` field to `Result`. Make the play view return 404 when there's no game file. Verify with `tests.py` cases: a failure record is listed as broken, a notes-only folder without `failure` is still ignored, and the play URL of a failure returns 404
- [x] 2.2 Read `evaluation.toml` into `Result` (`auto_outcome`, `auto_rules_met`, `failed_rules`, `outcome_is_auto`, `rules_met_is_auto`), with `meta.toml` values winning. A broken or unreadable `evaluation.toml` is ignored and logged. Verify with tests for "only automatic", "manual wins" and "broken evaluation file"
- [x] 2.3 Update the game, vendor and result templates: an "(auto)" mark on automatic values, the failure reason in place of the frame for failure records, and a failed-rules list with evidence on the result page. Verify with view tests asserting the mark, the reason text, no iframe for a failure, and both failed rules shown

## 3. Evaluation core: static checks, mapping, merge, storage

- [x] 3.1 Create `games/evaluation.py` with the check registry (id, kind, conclusiveness), the four static checks from design decision 4 returning pass/fail and evidence lines, and the loader for `<game>/checks.toml` (unknown check ids and out-of-range rule numbers raise a config error). Verify with unit tests on small HTML snippets for each check, and on a bad `checks.toml`
- [x] 3.2 Implement merging (conclusive checks override the judge, `unknown` without a judge, a recorded `source` per rule), the automatic outcome, and the atomic writing and reading of `evaluation.toml` per design decision 7. Verify with unit tests: judge-vs-check disagreement, `--no-judge` unknowns, broken outcome when `smoke.loads` fails, and that `meta.toml` bytes are unchanged after writing
- [x] 3.3 Add `arkanoid/checks.toml` and `pacman/checks.toml` with the mappings from design decision 5. Verify with a shipped-content test that both load and that every mapped rule number is within the game's `rules_total`

## 4. Browser smoke test and play-tests

- [x] 4.1 Add Playwright in a non-default `uv` dependency group: `uv add --group eval playwright`. Confirm that the production install path (`uv sync` as used by the deploy) doesn't pull it in, and document the one-time `uv run --group eval playwright install chromium` in `library/README.md`. Verify by reading the deploy's sync command, and by running the documented commands in fish
- [x] 4.2 Implement the smoke test per design decision 4: the game is served through `page.route` with `views.GAME_CSP`, the four screenshots are saved, and `loads`, `draws` and `reacts` are recorded. If Playwright is missing, the smoke checks are recorded as skipped and a hint is printed. Verify with browser tests (skipped without Playwright) on three tiny fixture games: one that works, one that throws on load, and one that loads an external script and gets blocked
- [x] 4.3 Implement the play-tests reading `window.gameState`, each skipped when a field it needs is missing, with a 60 s total cap. Verify with a browser test on a small fixture game that implements the rule-25 hook with fake movement, dots and enemy modes, checking that every play-test passes, and on a fixture without the hook, checking that all of them are skipped

## 5. AI judge and the command

- [x] 5.1 Factor the temp-folder, subprocess, timeout, log and stats handling out of `runner.execute` into a helper. Add `allowed_tools` to `claude_command` and `audit`. Verify that the existing runner tests pass unchanged, and add an audit test where a `Write` call fails a Read-only judge
- [x] 5.2 Implement the judge: build its temp folder (prompt, game, screenshots, `checks.json`, nothing naming the model), run it Read-only with `--judge-model` and `--judge-timeout`, parse and validate the JSON reply (every rule exactly once), and record the judge's cost and version. A contaminated, failed or unparseable judge run writes no evaluation and the command goes on. Verify with fake-claude tests: a valid reply, a missing rule, a non-JSON reply, and a `Read` outside the folder
- [x] 5.3 Add the `evaluate_game_results <game>` command with `--only <vendor>/<slug>` (repeatable), `--force`, `--no-judge`, `--judge-model` and `--judge-timeout`. It skips results already evaluated for the current prompt version, scores failure records without a browser or judge, and prints a summary line per result with rules met, outcome and judge cost. Document it in `library/README.md`. Verify with command tests using the fake claude and a fixture library: skip behaviour, the failure-record path, `--no-judge`, and the summary

## 6. Integration check

- [x] 6.1 Run `evaluate_game_results arkanoid --no-judge`, then without `--no-judge` for one result (`--only anthropic/claude-sonnet-5-5`). Check that each result folder gets an `evaluation.toml`, that no `meta.toml` changed (`git diff --stat` shows none), and that the gallery shows the automatic values with the "(auto)" mark
- [x] 6.2 Calibrate: evaluate every Arkanoid result with the judge, and compare against the two hand-written `rules_met` values (Opus 5, Sonnet 4.6). List any rule where judge and owner disagree, for the owner to check by playing. Record what was found in the change's design.md "Risks" section

## Workflow follow-up

- Rerun Pac-Man batch b1 with the new limit (`run_game_models pacman --batch b1`), then b2–b4, then `evaluate_game_results pacman`.
- Archive `add-pacman-game` and this change after review.
