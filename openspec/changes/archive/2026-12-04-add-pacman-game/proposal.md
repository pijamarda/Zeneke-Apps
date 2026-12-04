# Proposal

## Why

Arkanoid separates the models less than hoped: most of them produce a playable brick-breaker on the first try. A maze-chase game in the style of Pac-Man is harder to get right. It needs grid movement with buffered turns, wall collision, a tunnel, four enemies that each chase differently, timed scatter/chase/frightened modes and level progression. Each of these is a place where a weaker model breaks, so the results should differ more. The automated runner (`run_game_models`) already exists, so a new game costs only content files.

## What Changes

- New game folder `src/app/games/library/pacman/` with:
  - `game.toml`: name "Pac-Man", `prompt_version = 1`, `rules_total = 25`.
  - `prompt.md`: one prompt with 25 numbered, checkable rules. Like the Arkanoid prompt, it asks for one self-contained HTML file, forbids external resources and browser storage, and requires an original name, characters and maze. Pac-Man's name, characters, art and original maze must not be copied. The last rule asks every game to expose its live state as a read-only `window.gameState` in a fixed shape, so results can be play-tested automatically later.
  - `runs.toml`: every non-Fable Claude model, in four batches: `b1` Haiku (5.5, 4.5), `b2` Sonnet (5.5, 5, 4.6), `b3` Opus 4.x (4.8, 4.7, 4.6), `b4` Opus 5.x (5.5, 5). The three Fable models go in a separate `fable` batch, because they use usage credits on top of the plan.
- Tests that check the shipped Pac-Man prompt and `runs.toml`, as already done for Arkanoid.
- No changes to the gallery or runner code. Both already pick up any game folder that has `game.toml` and `prompt.md`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `games-gallery`: adds a requirement that the gallery ships a Pac-Man-style game with prompt v1 (25 rules, sandbox-safe, original look, with a state hook), next to the existing Arkanoid requirement.

## Impact

- Content only: three new files under `src/app/games/library/pacman/`.
- `src/app/games/tests.py` and `src/app/games/tests_runner.py` gain checks for the shipped game.
- `/games/` lists a second game once this is deployed. Results come later, from running the batches locally.
- Out of scope: running the batches themselves, models from other vendors, changes to the runner, and the automated evaluator that will use `window.gameState`. The evaluator is planned as a separate change, `add-game-evaluation`, and must also score existing Arkanoid results, which have no hook.
