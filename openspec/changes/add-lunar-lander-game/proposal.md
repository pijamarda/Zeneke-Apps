# Proposal

## Why

The benchmark no longer separates the current models. Arkanoid is saturated: 13 of 16 results score 20/20. Pac-Man still catches older models, but 15 of 16 current results score 24 or 25 out of 25. A plain lunar lander would be easier than Pac-Man, because its core is a few lines of physics. It becomes harder than Pac-Man when the prompt asks for three things the current games don't test, and when a checker can measure them:

- **exact physics**: constants and an integration order fixed in the prompt, checked to the number;
- **real collision**: the ship's polygon against the terrain, with legs and hull treated differently;
- **an autopilot** that has to land the ship by itself on seeded terrains. This is a real control problem, and it gives a score from 0 to 10 instead of a pass or fail.

## What Changes

- New game folder `src/app/games/library/lunar-lander/`, display name "Lunar Lander", with:
  - `game.toml`: `prompt_version = 1`, `rules_total = 26`, `play_tests = "lander"`.
  - `prompt.md`: 26 numbered, checkable rules (the draft is in design.md). It asks for a single sandbox-safe HTML file with an original look, exact physics constants, a seeded terrain with three pads, polygon collision, fixed landing limits, an autopilot, and a deterministic test hook `window.lander` with `reset(seed)`, `place(...)`, `step(ticks, input)`, `setAutopilot(on)` and `state()`.
  - `runs.toml`: the same models and batches as Pac-Man (`b1` to `b4`, `fable`, `g-low`, `g-high`).
  - `checks.toml`: maps the new lander checks to their rules.
- The evaluator picks a game's play-test suite from `game.toml` (`play_tests`). A missing value keeps today's `window.gameState` suite, so Arkanoid and Pac-Man results evaluate exactly as before.
- A new `lander` play-test suite. It uses the hook to check controls, pause, gravity, thrust, rotation, fuel, seeded terrain and pads, and the landing limits. It also flies the autopilot on 10 fixed seeds.
- Evaluations can record **metrics**: named scores with a value and a total. The lander records `autopilot`, the number of landings out of 10.
- The gallery shows a result's metrics as badges on its card and on its result page, for example "Autopilot 7/10".

**Open choice for Fer** (the coordinator picked this default, and it is easy to change at review): the autopilot counts as one rule (rule 22) that passes at 8 or more landings out of 10, *and* the exact count is shown as its own badge. The alternative is to count it only in `rules_met`, which would hide the spread between the top models.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `games-gallery`: ships the Lunar Lander game, its prompt v1 with the `window.lander` hook and its batches, and shows evaluation metrics on result cards and result pages.
- `game-evaluation`: play-test suites are chosen per game, and a lander suite (physics, terrain, landing and autopilot checks) is added. Evaluations can record metrics.

## Impact

- Content: four new files under `src/app/games/library/lunar-lander/`.
- Code: `games/browser_checks.py` (suite dispatch and the lander suite), `games/evaluation.py` (new check ids, metrics in `evaluation.toml`), `games/library.py` (`play_tests`, reading metrics), `templates/games/_result_card.html` and `result.html` (metric badges), plus tests and a small reference lander fixture for the browser tests.
- Runs cost more than Pac-Man, because the prompt is longer and needs a controller. The evaluation stays fast, because the hook runs the simulation without real time.
- Out of scope: running the batches themselves, changing the Arkanoid or Pac-Man prompts, and leaderboards or sorting by metric.
