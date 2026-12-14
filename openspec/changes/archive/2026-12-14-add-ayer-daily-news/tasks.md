# Tasks

## 1. Django App Scaffold & Library Loader

- [x] 1.1 Create the `src/app/ayer/` Django app (`__init__.py`, `apps.py`, empty `library/.gitkeep`), register `'ayer'` in `INSTALLED_APPS` and `AYER_LIBRARY_DIR = BASE_DIR / 'ayer' / 'library'` in `src/app/backend/settings.py`, and mount `path('ayer/', include('ayer.urls'))` in `src/app/backend/urls.py`; verify `uv run --project .. python manage.py check` from `src/app` exits 0 with zero issues.
- [x] 1.2 Implement `src/app/ayer/library.py` to discover and parse `YYYY/MM/DD/` editions (`image.webp` preferred over `image.png`, `meta.toml` via `tomllib`), enforce strict date & library-root path safety (rejecting invalid dates, traversal, malformed TOML, missing image, and escaping symlinks), sanitize story `source_url` to `http`/`https`, compute previous/next edition links, and format duration, cost (`~` for estimates, measured wins), and token labels; verify unit tests in `src/app/ayer/tests.py` covering discovery, ordering, precedence, symlinks, and formatting pass via `uv run --project .. python manage.py test ayer`.

## 2. Views, URLs, Templates & Site Navigation

- [x] 2.1 Implement `src/app/ayer/urls.py` and `src/app/ayer/views.py` for `/ayer/`, `/ayer/<YYYY>/`, `/ayer/<YYYY>/<MM>/`, `/ayer/<YYYY>/<MM>/<DD>/`, and `/ayer/<YYYY>/<MM>/<DD>/image/` (public access, `Cache-Control` header, `image/webp` vs `image/png`, 404 on invalid dates or empty year/month) plus English-language templates under `src/app/templates/ayer/` (`_crumbs.html`, `_edition_card.html`, `index.html`, `year.html`, `month.html`, `edition.html`) and any needed styles in `src/app/static/css/style.css` (artwork framing, collapsed `<details>` prompt box with "Copy prompt" button, drawn stories list underneath, and generation metrics); verify view tests in `src/app/ayer/tests.py` covering all routes, empty state, breadcrumbs, prev/next links, collapsed prompt, metrics precedence, unsafe URLs, and 404/traversal cases pass via `uv run --project .. python manage.py test ayer`.
- [x] 2.2 Add the public **Ayer** navigation link to `src/app/templates/base.html` and the **Ayer** card (with no sign-in note) to `src/app/templates/core/home.html`, and update `src/app/core/tests.py` for the modified `site-home` requirement; verify `uv run --project .. python manage.py test core` passes.

## 3. Validation Command & Daily Antigravity Skill

- [x] 3.1 Implement `src/app/ayer/management/commands/validate_ayer.py` supporting validating all editions or `--date YYYY-MM-DD` (checking date folder validity, in-library image presence, `meta.toml` parsing, required `title`, `image_prompt`, non-empty `story` entries with `headline` and `summary`, valid `http`/`https` `source_url` values, and non-negative numeric metrics) and add command tests to `src/app/ayer/tests.py`; verify `uv run --project .. python manage.py test ayer` and `uv run --project .. python manage.py validate_ayer` pass.
- [x] 3.2 Create `.agents/skills/ayer-daily-edition/SKILL.md` documenting the daily Antigravity `/schedule` workflow (compute yesterday's date in `Europe/Madrid` with optional explicit date override, pull `origin/main` cleanly, skip idempotently if the date folder exists, record wall-clock timestamps, research yesterday's 3–5 top global news stories in English, generate one tasteful non-explicit `16:9` multi-story Nano Banana 3 illustration, convert to `image.webp` via `uvx --with pillow` with `image.png` fallback, write `meta.toml` with measured duration and estimated API-equivalent cost/tokens, run `validate_ayer` and `manage.py test ayer`, and commit & push to `main`) and update `README.md` with Ayer in the apps table; verify the skill file has valid YAML frontmatter and all documented shell commands work in both fish and bash.

## 4. Full Verification

- [x] 4.1 Run the full Django test suite (`uv run --project .. python manage.py test` from `src/app`) and `uv run --project .. python manage.py validate_ayer`; verify all tests pass with zero failures and no unintended changes outside the scope of this change.

## Workflow follow-up

- Open a pull request from `feat/ayer-daily-news` to `main` and wait for CI checks and review before merging.
- After merging to `main` and confirming production deploy succeeds, run the `ayer-daily-edition` skill once manually to publish the first live edition and verify `/ayer/` on `apps.zeneke.com`.
- Configure the recurring Antigravity cron trigger (`0 8 * * *`, `Europe/Madrid`) invoking `ayer-daily-edition`.
- Archive the `add-ayer-daily-news` change via OpenSpec once shipped.
