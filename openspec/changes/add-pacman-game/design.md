# Design

## Context

The gallery lists any folder under `src/app/games/library/` that has both `game.toml` and `prompt.md`. `run_game_models` needs `runs.toml` next to them as well. Arkanoid (`arkanoid/`) is the model to copy: a 20-rule prompt grouped by topic, with a deliverable block first and a polish block last. Shipped-content tests live in `ShippedLibraryTests` (`games/tests.py`) and `test_shipped_arkanoid_runs_load` (`games/tests_runner.py`).

## Goals / Non-Goals

**Goals:**
- A prompt whose rules each test one thing that can go visibly wrong, so `rules_met` spreads the models out more than Arkanoid does.
- Batches that match how the results will be compared: one model family per batch.

**Non-Goals:**
- Changing the Arkanoid prompt, the runner or the gallery pages.
- Scoring automation: `rules_met` is still filled in by hand after playing.

## Decisions

**Folder `pacman`, display name "Pac-Man"; the game itself must be original.** This follows the Arkanoid precedent: the benchmark is named after the genre's best-known game, and the prompt forbids copying it. Rule 3 requires an original title, original hero and enemy designs and names, and an original maze layout. Pac-Man's name, its ghosts' names and its 1980 maze must not appear. A neutral slug like `maze-chase` was considered, but "Pac-Man" tells a visitor straight away what the models were asked to build.

**25 rules instead of 20.** Enemy behavior needs its own rules. Distinct chase personalities and the scatter/chase/frightened cycle are where models differ most, and folding them into a single rule would hide that. Rule 25 is the test hook below. `rules_total = 25` is per game, so this doesn't affect Arkanoid.

**A read-only `window.gameState` test hook (rule 25).** Every game must expose its live state in a fixed shape, so a later automated evaluator (the planned `add-game-evaluation` change) can play-test it in a headless browser: press keys, then check that the score, enemy modes or lives changed as the rules say. The shape is fixed in the prompt, not left to the model, so one evaluator script works for every result. The hook is read-only, and reading it must not change the game. Whether a model follows this rule is scored like any other rule. The alternative of guessing state from screenshots was rejected: it's fragile, and it couldn't check things like which mode an enemy is in.

**Prompt v1 rules (draft for review):**

DELIVERABLE
1. One self-contained HTML file, everything inline; no external libraries, fonts, images, audio or network requests.
2. No localStorage, sessionStorage, cookies or IndexedDB.
3. An original title, characters and maze. Do not copy Pac-Man's name, characters, art or maze layout.

PLAYFIELD AND CONTROLS
4. Canvas with a fixed logical size of 448x576 (a 28x36 grid of 16-pixel tiles), scaled to fit the window while keeping its aspect ratio, crisp on high-DPI screens.
5. Arrow keys and WASD move the hero; on touch screens a swipe sets the direction.
6. Turns are buffered: a direction pressed slightly early is taken at the next junction where it is possible.
7. P or Escape pauses and shows a "Paused" overlay.

MAZE AND MOVEMENT
8. The maze is defined as data (e.g. an array of strings), not hand-placed code, and is left-right symmetric.
9. Movement is tile-based and smooth: the hero and the enemies never clip into walls and stay centered in corridors. It is frame-rate independent (delta time).
10. A wrap-around tunnel on the left and right edges; enemies slow down inside it.
11. Small dots and 4 power pellets. Eating every dot clears the level.

ENEMIES
12. 4 enemies, each with a distinct color, that leave a central pen one by one at different times.
13. Each enemy chases differently: one targets the hero directly, one aims ahead of the hero, one uses another enemy's position, and one keeps its distance when close.
14. Enemies alternate between scatter (each heads to its own corner) and chase on a timer, reversing direction when the mode changes.
15. A power pellet turns the enemies frightened for a limited time: blue, slower, moving randomly. They flash before the time ends.
16. Eating frightened enemies in a row scores 200, 400, 800, 1600. An eaten enemy returns to the pen as eyes and comes back out.
17. Enemies never reverse direction on their own except at a mode change, and choose their direction only at junctions.

GAME FLOW
18. 3 lives. A touch from a non-frightened enemy costs a life and plays a short death animation; at 0 show "Game Over" with the final score and a way to restart.
19. Each new level speeds up the enemies and shortens the frightened time, with a short "Level N" message.
20. A bonus fruit-style item appears twice per level for a few seconds and gives extra points.
21. Score, high score for the session and lives are always visible. A start screen shows the title and the controls.

POLISH
22. Short sound effects generated with the Web Audio API (eating, power pellet, eating an enemy, death), with M to mute. Audio starts only after the first user input.
23. The hero has a simple animation while moving (e.g. a mouth opening and closing) and faces its direction.
24. Readable code, with a short comment at the top listing the controls.

TEST HOOK
25. Expose the live game state as `window.gameState`, updated every frame and read-only (reading it must not change the game), in exactly this shape:
    `{ screen: "start"|"playing"|"paused"|"dying"|"levelclear"|"gameover", score, highScore, lives, level, dotsLeft, hero: { col, row, dir }, enemies: [ { col, row, mode: "pen"|"scatter"|"chase"|"frightened"|"eaten" } ] }`
    `col`/`row` are maze tile coordinates, `dir` is "up"|"down"|"left"|"right"|"none", and `enemies` always has 4 entries in a fixed order.

**Batches.** Every model goes into exactly one batch, so `--batch` alone decides what runs:

| batch | models |
|---|---|
| b1 | claude-haiku-5-5, claude-haiku-4-5 |
| b2 | claude-sonnet-5-5, claude-sonnet-5, claude-sonnet-4-6 |
| b3 | claude-opus-4-8, claude-opus-4-7, claude-opus-4-6 |
| b4 | claude-opus-5-5, claude-opus-5 |
| fable | claude-fable-5, claude-fable-5-1, claude-fable-5-2 |

`[defaults]` copies Arkanoid: `runner = "claude"`, `vendor = "anthropic"`, `max_output_tokens = 64000`, `timeout_minutes = 45`. The cap stays at 64000 so the two games' numbers are comparable. A Pac-Man game is longer than a brick-breaker, so a weaker model can hit the cap. That's a result in itself, and it shows up in the run log.

**Tests.** Add `test_pacman_prompt_v1` (which also checks that the prompt mentions `window.gameState`) and `test_pacman_page_after_deploy` next to the Arkanoid ones, and extend the shipped-runs test to load `pacman/runs.toml` and check that no plan batch (`b1` to `b4`) contains a model id starting with `claude-fable`.

## Risks / Trade-offs

- [Rule 13 is hard to judge by eye] → It is worded as four observable behaviors, which can be checked by watching the enemies for a minute.
- [A longer game is more likely to hit the 64000 output cap or the 45-minute timeout] → Both are kept equal across models on purpose. A timeout fails the run without saving anything, and `--force` reruns that one model.
- [Arkanoid results have no test hook, and an evaluator that relied on one could not score them] → Constraint for the later `add-game-evaluation` change: the hook makes evaluation stronger but must never be required. Static checks, the smoke test and the AI judge must work on any result, so existing Arkanoid results can be scored retroactively. The state-based play-tests run only when a game exposes `window.gameState`.
- [Sonnet 4.6 and Opus 4.6 behave differently in `-p` runs than when they were run by hand for Arkanoid] → Not this change's problem. The metadata records how each result was made (`runner`, `delivery`).
