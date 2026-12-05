# Proposal

## Why

On a game page (`/games/arkanoid/`, `/games/pacman/`) the prompt box sits above the results and fills most of the first screen (up to 24rem of text), so visitors have to scroll past it before they see any result card or its screenshot. The screenshots are the most interesting part of the page and should be what visitors see first.

## What Changes

- The prompt on the game page becomes a collapsible section, **collapsed by default**: its header row (title, version badge, "Copiar prompt" button) stays visible, and the text opens with one click.
- "Copiar prompt" keeps working while the prompt is collapsed.
- The prompt text stays in the page exactly as stored (only hidden), so it is still verbatim and findable.
- Results and their screenshots move up to the first screen as a consequence. Nothing else on the page changes; vendor and result pages are untouched.

Assumptions (not stated in the request): collapsed is the default on every visit (no remembered state), and the prompt stays above the results rather than moving below them.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `games-gallery`: "Game page shows the prompt and all results" changes so the prompt is shown in a section that starts collapsed and can be expanded and copied.

## Impact

- `src/app/templates/games/game.html` (prompt section markup and copy script).
- `src/app/static/css/style.css` (styles for the collapsible header).
- `src/app/games/tests.py` (`GalleryPageTests`).
- No data, URL, dependency or deployment changes.
