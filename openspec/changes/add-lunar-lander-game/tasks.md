# Tasks

## 1. Game content and prompt

- [ ] 1.1 Create `src/app/games/library/lunar-lander/game.toml` with `name = "Lunar Lander"`, `prompt_version = 1`, `rules_total = 26`, `play_tests = "lander"` and the same header comment as Pac-Man's; verify it parses as TOML
- [ ] 1.2 Write `src/app/games/library/lunar-lander/prompt.md` with the 26 rules from design.md under the same headings and in the same plain style as the Pac-Man prompt, with the `window.lander` shape written out exactly; verify the rules are numbered 1 to 26 with no gaps
- [ ] 1.3 Create `src/app/games/library/lunar-lander/runs.toml` with Pac-Man's defaults, runs and batches; verify `uv run --project .. python manage.py run_game_models lunar-lander --list` from `src/app` shows 19 runs, all "to run"
- [ ] 1.4 Add `test_lander_prompt_v1` and `test_lander_page_after_deploy` to `ShippedLibraryTests` in `games/tests.py`, and extend the shipped-runs test in `games/tests_runner.py` for `lunar-lander` (no Fable in b1 to b4); verify with `uv run --project .. python manage.py test games`

## 2. Play-test suite per game

- [ ] 2.1 Read `play_tests` in `library._load_game` (default `gamestate`) and pass it from `evaluate_game_results` to `run_browser_checks`; an unknown name raises `EvaluationConfigError` naming the `game.toml`; verify with a unit test for the unknown name
- [ ] 2.2 Move the current play-tests behind the `gamestate` suite name, with no change in behaviour; verify the existing `tests_browser.py` and `tests_evaluation.py` pass unchanged

## 3. Lander suite

- [ ] 3.1 Add a reference lander fixture to `tests_browser.py` that follows the prompt's physics and hook exactly, with a simple autopilot; verify it loads and its autopilot lands seeds 1 to 10 in a test
- [ ] 3.2 Register the lander check ids in `evaluation.CHECKS` with the conclusive flags from design.md, and implement `play.lander_hook`, `play.start_to_playing`, `play.pause` and `play.lander_thrust_key` for the `lander` suite; verify they pass on the fixture and fail on a fixture variant without the hook
- [ ] 3.3 Implement `play.lander_physics` and `play.lander_fuel` with expected and actual values in the evidence; verify they pass on the fixture and fail on wrong-gravity and no-clamp variants
- [ ] 3.4 Implement `play.lander_terrain`, `play.lander_pads` and `play.lander_landing`; verify they pass on the fixture and fail on a variant that lands on any terrain and a variant with random (unseeded) terrain
- [ ] 3.5 Implement `play.lander_autopilot`, with the in-page per-tick flight and the speed-jump and fuel guards; verify it passes on the fixture, and that a teleporting-autopilot variant counts as crashes with the tick in the evidence
- [ ] 3.6 Write `src/app/games/library/lunar-lander/checks.toml` mapping the lander checks to rules 5, 6, 9, 10, 11, 12, 15, 18, 22 and 26; verify `load_rule_map` accepts it in a test

## 4. Metrics

- [ ] 4.1 Let a suite return metrics, have the lander suite return `autopilot` (label "Autopilot", total 10), and write `[[metric]]` entries in `evaluation.toml`, also when the judge fails; verify with a `tests_evaluation.py` test that writes and reads back a metric
- [ ] 4.2 Read metrics in `library._read_evaluation` into `Result.metrics`, ignoring and logging broken entries; verify with a `games/tests.py` test that covers a good and a broken entry
- [ ] 4.3 Show metric badges with an `(auto)` marker on `_result_card.html` and `result.html`; verify with a view test that a lander result with an autopilot metric shows "Autopilot 7/10" and a Pac-Man result shows no metric badge
- [ ] 4.4 Document `play_tests`, the lander hook and metrics in `src/app/games/library/README.md`; verify the documented commands run as written in fish

## 5. Integration check

- [ ] 5.1 Run `evaluate_game_results lunar-lander --no-judge` against a temporary result holding the reference fixture, and open `/games/lunar-lander/` on the dev server: the card shows "Autopilot 10/10 (auto)", and the Arkanoid and Pac-Man pages look as before

## Workflow follow-up

- Run the batches locally, one at a time: `uv run --project .. python manage.py run_game_models lunar-lander --batch b1` (then b2, b3, b4, g-low, g-high).
- Evaluate them with `evaluate_game_results lunar-lander`.
- Archive the change after review.
