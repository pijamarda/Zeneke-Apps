# Tasks

Run tests from `src/app` with `uv run --project .. python manage.py test <label>`.

## 1. App skeleton and content

- [ ] 1.1 Create the `games` Django app (`apps.py`, empty `urls.py`, `tests.py`), add it to `INSTALLED_APPS`, add the `GAMES_LIBRARY_DIR` setting defaulting to `BASE_DIR / 'games' / 'library'`, and mount `games/` in `backend/urls.py`; verify `python manage.py check` passes
- [ ] 1.2 Add `games/library/arkanoid/game.toml` (`name = "Arkanoid"`, `prompt_version = 1`, `rules_total = 20`) and `prompt.md` with the exact text from the design appendix; verify `tomllib` parses `game.toml` and `prompt.md` matches the appendix

## 2. Library loader

- [ ] 2.1 Implement `games/library.py` (design decision 2): `Game` and `Result` dataclasses, listing games, results grouped by vendor, vendor display names, `meta.toml` parsing with fallback to the folder name, outcome mapping, the old-prompt flag, and skipping hidden or non-slug entries and result folders without `index.html`; verify with unit tests on a temporary library, including a malformed `meta.toml` that is logged and treated as absent
- [ ] 2.2 Add the path-inside-library guard (`Path.is_relative_to` after `resolve()`) to every lookup; verify a unit test that a symlink or `..` pointing outside the library is never returned

## 3. Pages

- [ ] 3.1 Add the slug path converter and the `index`, `game`, `vendor`, `result` URLs and views, raising `Http404` for unknown or invalid segments and for vendors with no results; verify tests for each 404 scenario in the spec, including `..`, a dot-prefixed segment, upper case and an encoded slash
- [ ] 3.2 Write `templates/games/index.html`, `game.html` (prompt in `<pre>`, version badge, Copiar prompt button, results grouped by vendor, outcome and `rules_met/rules_total`, prompt antiguo badge, empty-state message) and `vendor.html`, all with breadcrumbs; verify tests for the index, game, vendor and breadcrumb scenarios, and that every page answers 200 to an anonymous client
- [ ] 3.3 Write `templates/games/result.html` with the sandboxed iframe (`sandbox="allow-scripts allow-pointer-lock"`, no `allow-same-origin`), a Pantalla completa link to the raw file, and the notes; verify tests for the full-notes, no-notes and old-prompt scenarios and for the iframe attribute

## 4. Sandboxed raw game

- [ ] 4.1 Add the `play` view serving `index.html` with the CSP, `X-Frame-Options: SAMEORIGIN` (via `@xframe_options_sameorigin`) and `Cache-Control` from design decision 4; verify tests that the CSP contains `sandbox allow-scripts`, `connect-src 'none'` and no `allow-same-origin`, and that the gallery pages still send `X-Frame-Options: DENY`
- [ ] 4.2 Check the sandbox in a real browser: run the dev server with a small test game that tries `document.cookie`, `localStorage` and a `fetch('/')`, open its result page and its raw URL with Playwright, and verify the game renders, all three attempts fail, and the frame is not blocked by `frame-ancestors` (if it is, apply the fallback in design Risks and re-run)

## 5. Home page and navigation

- [ ] 5.1 Add the Juegos card to `templates/core/home.html` for every visitor and a Juegos link to the navbar in `templates/base.html`; update `core/tests.py` `HomePageTests` so anonymous and kid visitors see a link to `/games/` with no sign-in note on it, and verify the `core` tests pass
- [ ] 5.2 Add a test that reads the real library and checks Arkanoid is listed, its prompt has rules numbered 1 to 20 and `rules_total` is 20; verify it passes

## 6. Docs and integration

- [ ] 6.1 Add `games/library/README.md` explaining how to add a result (folder layout, `meta.toml` fields and allowed `outcome` values, bumping `prompt_version` when `prompt.md` changes), with shell steps that work in fish and bash; verify by following it to add a throwaway result locally, then delete it
- [ ] 6.2 Run the full test suite and `python manage.py check --deploy` with production-like settings; verify all tests pass and no new warnings appear

## Workflow follow-up

- After merge and deploy, Fer runs prompt v1 in each model and commits the results following `games/library/README.md`.
- Archive the change once it is deployed.
