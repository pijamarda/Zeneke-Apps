# Tasks

## 1. Capture

- [ ] 1.1 In `games/browser_checks.py`, take a canvas-cropped shot (largest visible `<canvas>`, full viewport if none) at the same moment as `01-start`, and expose its path on `BrowserReport` (e.g. `cover_shot`); verify with a new `tests_browser.py` test that a 448x576 fixture canvas yields a PNG of that size and a no-canvas fixture yields the viewport size (skipped without Playwright, like the others).
- [ ] 1.2 In `evaluate_game_results`, copy that shot to `<result>/screenshot.png` right after the browser step and before the judge, never touching `cover.png`; verify with `EvaluateCommandTests` that a stubbed report with a shot writes `screenshot.png` even when the judge fails, leaves an existing `cover.png` unchanged, and writes nothing when the browser checks were skipped.

## 2. Backfill mode

- [ ] 2.1 Add `--screenshots-only` to `evaluate_game_results`: browser step only, results with a game file, skip existing `screenshot.png` unless `--force`, respect `--only`, no judge and no `evaluation.toml`, error with `INSTALL_HINT` when Playwright is missing; verify with command tests for each scenario in the game-evaluation delta spec.
- [ ] 2.2 Document `screenshot.png`, `cover.png` and the backfill command in `games/library/README.md` (folder tree and a short section), with commands that work in fish; verify the documented commands match the command's `--help`.

## 3. Gallery

- [ ] 3.1 Add `picture_file` to `library.Result` (`cover.png`, else `screenshot.png`, else None; regular files inside the library only); verify with `LibraryLoaderTests` and `LibraryContainmentTests` cases for both files, one file, none, and a symlink pointing outside.
- [ ] 3.2 Add the `picture` view and URL (`<game>/<vendor>/<model>/picture/`): `image/png`, `Cache-Control: public, max-age=3600`, 404 for no picture or unknown result; verify with tests for an anonymous 200 with headers and both 404 cases.
- [ ] 3.3 Show the picture in `_result_card.html` (3:4 box, `object-fit: contain`, lazy, alt = model name, `?v=<mtime>`) with a same-size placeholder when there is none, styles beside `.app-card`; verify with `GalleryPageTests` that a card links the picture URL and a broken result shows the placeholder, and by viewing `/games/arkanoid/` locally with the runserver command from the README.

## 4. Integration

- [ ] 4.1 Run the full games test suite (`uv run --project .. python manage.py test games` from `src/app`) and verify it passes.
- [ ] 4.2 On Fer's machine with the `eval` group, run `--screenshots-only` for `arkanoid` and `pacman`, check the pictures look right on `/games/arkanoid/` and `/games/pacman/` locally, and commit the PNGs.

## Workflow follow-up

- Archive the change once it is merged and deployed (OpenSpec-only PR, so no CI run).
