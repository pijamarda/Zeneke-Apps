# Proposal

## Why

Two problems showed up with the first Pac-Man batch. First, every result's `rules_met`, `outcome` and `note` still has to be filled in by hand after playing the game. That doesn't scale to 13 models per game, and it's the slowest step. Second, when a model fails on its own, the runner treats it like an infrastructure error: it stops the batch and records nothing. Haiku 5.5 spent its whole output budget thinking without writing a line, so Haiku 4.5 never ran and the gallery doesn't show the failure. That failure is a real result, so it should be recorded, and the batch should go on.

## What Changes

- **Model failures are recorded, and the batch continues.** When a run fails because of the model (it hit the output-token limit, hit the time limit, or delivered no HTML), the runner writes a `meta.toml` with `outcome = "broken"`, the failure reason and the run's measurements, then starts the next model. Infrastructure errors (sign-in, usage limit, unknown model, a runner that cannot start, any error not known to be the model's fault) and contaminated runs still stop the batch, as before. A recorded failure counts as a result: it's skipped on later runs unless `--force` is given.
- **The gallery shows recorded failures** as "Roto", with the failure reason and no playable game. **BREAKING** for the current rule that a folder without a game file is ignored: a folder with no game file but a recorded failure is now listed.
- **Pac-Man runs at a 128000-token output limit.** Pac-Man's `runs.toml` defaults change from 64000 to 128000, which is the models' own maximum, so the limit itself isn't what gets tested. Arkanoid stays at 64000. The 45-minute timeout remains the per-run budget.
- **A new `evaluate_game_results <game>` command** scores each result without anyone playing it:
  - **Static checks** on the HTML: no browser storage, no external resources, Web Audio present, a canvas present.
  - **A headless-browser smoke test** with the gallery's own sandbox policy: the game loads without errors, draws something and reacts to input. Screenshots are taken along the way.
  - **State-based play-tests**, only when the game exposes `window.gameState` (Pac-Man rule 25).
  - **A fixed AI judge** (`claude -p`, Opus 5.5 by default, isolated and audited like the game runs). It reads the prompt, the code, the screenshots and the check results, and decides each rule with evidence.
  - Deterministic checks win over the judge on the rules they cover.
  - The verdict goes into a separate `evaluation.toml` next to `meta.toml`: the rules met, a pass/fail with evidence for each rule, an automatic outcome, and the judge model with its cost. Hand-written `meta.toml` values are never overwritten.
  - It works on any result, with or without the hook, so existing Arkanoid results can be scored after the fact.
- **The gallery shows the evaluation.** When `meta.toml` has no hand-written outcome or rules_met, the result shows the automatic ones, marked as automatic. The result page lists failed rules with their evidence.

## Capabilities

### New Capabilities

- `game-evaluation`: automatically scores gallery results against their game's numbered rules, using static checks, a sandboxed browser test, optional state-based play-tests and an AI judge, and stores the verdict per result.

### Modified Capabilities

- `game-generation-runs`: model-caused failures (output limit, timeout, no HTML) are recorded as broken results, and the batch continues. Only infrastructure errors and contamination stop it. A recorded failure counts as an existing result.
- `games-gallery`: lists recorded failures, and shows the automatic evaluation wherever no hand-written value exists.

## Impact

- Code: `games/runner.py` and `run_game_models` (failure classification, writing failure records, `has_result`), `games/library.py`, `games/views.py` and the result templates (failure records, evaluation display), plus a new `games/evaluation.py` module, an `evaluate_game_results` command, and a small Playwright script.
- Dependencies: Playwright and its Chromium, in a separate `uv` dependency group that is only needed on the owner's machine. The production deploy doesn't install it.
- Content: `pacman/runs.toml` gets `max_output_tokens = 128000`. New `evaluation.toml` files appear next to results once the command has run.
- Cost: one judge run per evaluated result, on the owner's plan.
- Out of scope: other vendors' runners, scoring "feel" or difficulty, and re-running models.
