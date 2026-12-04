# Tasks

## 1. Game content and prompt

- [x] 1.1 Create `src/app/games/library/pacman/game.toml` with `name = "Pac-Man"`, `prompt_version = 1`, `rules_total = 25`, and the same header comment as Arkanoid's; verify the file parses as TOML
- [x] 1.2 Write `src/app/games/library/pacman/prompt.md` with the 25 rules from design.md under the same headings, in the same plain style as the Arkanoid prompt, with the `window.gameState` shape in rule 25 written out exactly; verify the rules are numbered 1 to 25 with no gaps
- [x] 1.3 Add `test_pacman_prompt_v1` (version 1, 25 rules numbered 1 to 25, "ONE self-contained HTML file", "Do not use localStorage", `window.gameState` mentioned, listed by `library.list_games()`) and `test_pacman_page_after_deploy` (`/games/pacman/` shows v1 and rule 25) to `ShippedLibraryTests` in `src/app/games/tests.py`; verify with `uv run --project .. python manage.py test games` from `src/app`

## 2. Batched model list

- [x] 2.1 Create `src/app/games/library/pacman/runs.toml` with Arkanoid's `[defaults]` and one `[[run]]` per model in the batches from design.md (b1 Haiku, b2 Sonnet, b3 Opus 4.x, b4 Opus 5.x, fable), each with `model` and `slug` set to the full model id and a display `name`; verify with `uv run --project .. python manage.py run_game_models pacman --list` from `src/app`, which shows 13 runs, all "to run"
- [x] 2.2 Extend the shipped-runs test in `src/app/games/tests_runner.py` to load `pacman/runs.toml` and assert that batches `b1` to `b4` hold no model id starting with `claude-fable`, and that `b3` is exactly Opus 4.8, 4.7 and 4.6; verify with `uv run --project .. python manage.py test games`
- [x] 2.3 Update `src/app/games/library/README.md` so its examples aren't Arkanoid-only (mention that each game has its own `runs.toml` and batches, with a `pacman --batch b1` example); verify the documented `--list` command runs as written in fish

## 3. Integration check

- [x] 3.1 Run the dev server and open `/games/`: it lists Arkanoid and Pac-Man. `/games/pacman/` shows the full prompt v1 with no results. Verify by loading both pages

## Workflow follow-up

- Run the plan batches locally, one at a time: `uv run --project .. python manage.py run_game_models pacman --batch b1` (then b2, b3, b4).
- Play each result and fill in `outcome`, `rules_met` and `note` in its `meta.toml`.
- Archive the change after review.
