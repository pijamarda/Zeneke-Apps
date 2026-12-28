# Proposal

## Why

On a computer where Playwright's Chromium was never downloaded, `evaluate_game_results` carries on without the browser. Every result then gets a judge-only evaluation: no screenshot, no automatic outcome, no play-tests and no metrics, and the judge is still paid for. This happened with the first Lunar Lander evaluation (10 results, about $3.60) on a new machine. The browser lives in a per-machine cache, so this happens again on every new computer.

## What Changes

- When Chromium is missing, the command installs it once by itself (`playwright install chromium` with the same Python), says so, and tries again. This holds for a full evaluation and for `--screenshots-only`.
- If the browser still can't start, a full evaluation stops before evaluating anything, so no judge run is paid for. The error names the install commands. **BREAKING** (behaviour): before, it went on with the browser checks skipped.
- A new `--no-browser` flag keeps the old behaviour on purpose: static checks and the judge only, with the browser checks skipped.
- The README's one-time setup says the Chromium step is now automatic.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `game-evaluation`: the evaluator installs its browser on first use, and a full evaluation needs the browser unless `--no-browser` is given.

## Impact

- `games/browser_checks.py` (a function that makes sure the browser can start, installing Chromium when it is missing) and `games/management/commands/evaluate_game_results.py` (calls it first, new flag).
- Tests in `games/tests_evaluation.py` and `games/tests_browser.py`, with the install mocked.
- `src/app/games/library/README.md`.
- The installer downloads Chromium (about 150 MB) the first time on each machine. It needs network access to Playwright's download host.
