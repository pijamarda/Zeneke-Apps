# Proposal

## Why

Fer wants to compare how different AI models build the same simple game (Arkanoid, Tetris, ...) in one shot from one precise prompt, and to play and share the results. Today there is no place on Zeneke to keep those results side by side, and each game is code that nobody reviewed, so it cannot simply be dropped onto the same site that holds the family sign-ins.

## What Changes

- Add a public **Juegos** section at `/games/` that is browsable at every level of its URL:
  - `/games/` lists the games.
  - `/games/<game>/` shows the game's prompt and every result, grouped by vendor.
  - `/games/<game>/<vendor>/` shows only that vendor's results.
  - `/games/<game>/<vendor>/<model>/` is the play page for one result, with its notes.
- Results are **files in the repository**, not database rows: each game has a versioned `prompt.md`, and each result is a folder with the model's untouched `index.html` and a small `meta.toml` (model name, date run, prompt version, whether it worked first try, rules met, note). Adding a result is a commit, which CI deploys.
- Every generated game runs **sandboxed**: it is shown in an iframe without same-origin rights, and the raw file is served with a sandbox Content-Security-Policy, so it cannot read cookies, call the app or reach the network.
- Ship the first game, **Arkanoid**, with prompt v1: 20 numbered, checkable rules (single self-contained HTML file, no storage, original look, paddle-angle physics, no tunneling, data-defined levels, three brick types, power-ups, lives, Web Audio sound), detailed enough to show differences between models. No model results are included; Fer adds them by hand.
- Add a **Juegos card** to the home page for every visitor.
- Out of scope: generating games through vendor APIs (a later change can write the same files), uploading results from the browser, voting or comments, a per-model page across games.

## Capabilities

### New Capabilities
- `games-gallery`: The public `/games/` section: how games and results are laid out on disk, the browsable URL levels, the play page, the sandbox that isolates each generated game, and the prompt shown for each game.

### Modified Capabilities
- `site-home`: The home page shows a Juegos card to every visitor, next to Bingo and Fercoins.

## Impact

- **Code**: a new Django app `games` (views, URLs, templates) mounted at `games/` in `backend/urls.py`, and its content folder `src/app/games/library/` holding `arkanoid/prompt.md`. `templates/core/home.html` gets the new card and `templates/base.html` a navbar link.
- **Dependencies**: none new. Metadata is TOML read with the standard library `tomllib`.
- **Data**: no models or migrations.
- **Security**: the raw game view sets its own CSP and allows same-origin framing; the rest of the site keeps `X-Frame-Options: DENY`.
- **Deploy**: the content ships inside the image like the rest of `src/`; no change to Docker, Caddy or CI.
