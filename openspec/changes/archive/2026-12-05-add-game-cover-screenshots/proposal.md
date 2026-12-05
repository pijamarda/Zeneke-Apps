# Proposal

## Why

The game and vendor pages list results as plain text cards (name, outcome, rules, cost). Every game has an original name and its own look on its start screen, so a picture of it would make the list easier to scan and far more fun to browse. The evaluator already takes that picture in a headless browser and then throws it away.

## What Changes

- The evaluator keeps the start-screen screenshot it already takes, cropped to the game's canvas, as `screenshot.png` in the result folder, so it is committed with the result.
- A new evaluator mode refreshes only the screenshots: no static checks written, no judge, no cost. It backfills the results that exist today.
- A hand-made `cover.png` in a result folder wins over the automatic screenshot and is never overwritten.
- The gallery serves the result's picture at a public URL under the result.
- Result cards on the game and vendor pages show the picture on top, at a fixed portrait ratio and without cropping. Results with no picture, such as recorded failures, show a neutral placeholder.
- `games/library/README.md` documents the two picture files and the backfill command.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `games-gallery`: result cards show a picture of the game; a new public URL serves it; a hand-made cover wins over the automatic one.
- `game-evaluation`: the evaluator stores the start-screen screenshot in the result folder, and can refresh screenshots alone without a judge.

## Impact

- Code: `games/browser_checks.py` (canvas crop), `games/management/commands/evaluate_game_results.py` (save, new flag), `games/library.py` (picture lookup), `games/views.py` and `games/urls.py` (picture view), `templates/games/_result_card.html` and CSS for the card.
- Content: one PNG per result in `games/library/` (about 50 to 200 KB each, roughly 2 MB for the 14 games there today).
- Dependencies: none new. Capture needs the existing optional `eval` group (Playwright) on the owner's machine; the server only serves files.
- Tests: library, view and card tests with fixture files; a browser test for the crop, skipped without Playwright like the existing ones.
