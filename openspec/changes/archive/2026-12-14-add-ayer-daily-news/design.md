# Design

## Context

See `proposal.md` for motivation and `specs/ayer/spec.md` and `specs/site-home/spec.md` for behavioral requirements.

Zeneke-Apps is a single Django 6.0 project (`src/app/`) deployed as a Docker container via `.github/workflows/deploy.yml` on every push to `main`. The existing `games` app (`src/app/games/library.py`) established the pattern for file-backed content stored inside the repository (`src/app/games/library/`) and read with Python's standard-library `tomllib` with no database migrations. Antigravity cloud sessions for this repository automatically install OpenSpec and Python dependencies via `.agents/environment.json`, have GitHub push access, and include built-in web search and Nano Banana 3 image generation (`generate_image`) without requiring a separate Gemini API key.

## Goals / Non-Goals

**Goals:**
- Mirror `games`'s file-backed architecture so adding a daily edition requires only committing an image and `meta.toml` — zero database migrations and zero new runtime Python dependencies.
- Keep daily pages fast, safe, and visually consistent with the rest of Zeneke-Apps (`base.html`, Bootstrap 5 dark theme) while presenting all Ayer copy in English.
- Keep repository growth small by preferring compressed WebP images (~120–200 KB/day) while supporting PNG fallback.
- Provide a deterministic validation gate (`validate_ayer` + unit tests) that the scheduled Antigravity run executes before pushing straight to `main`.
- Keep the daily automation instructions version-controlled in the repository (as a reusable `.agents/skills/ayer-daily-edition/` skill) so the Antigravity cron trigger stays minimal and maintainable.

**Non-Goals:**
- Calling the paid Gemini API directly from GitHub Actions or the VPS.
- Running a cron daemon or background worker inside the Django container or on the VPS.
- Storing editions in SQLite or adding Django admin editing flows.
- Interactive user features (voting, comments, RSS, full-text story search).

## Decisions

### 1. File-backed Django app (`src/app/ayer/`) over static HTML per day or SQLite models
- **Decision**: Create a new Django app `ayer` registered in `INSTALLED_APPS`, mounted at `ayer/` in `src/app/backend/urls.py`, reading editions from `settings.AYER_LIBRARY_DIR` (default `BASE_DIR / 'ayer' / 'library'`).
- **Rationale**: Rendering editions through shared Django templates (`templates/ayer/`) inherits `base.html` and lets future UI changes apply retroactively to every past edition, whereas committing standalone `index.html` files locks old days to stale markup. File-backed storage avoids DB migrations and fits git-based publishing directly from Antigravity `/schedule`.
- **Alternatives considered**:
  - *Raw `news/YYYY/MM/DD/index.html` files*: harder to keep visually consistent, risk of malformed HTML, no automatic prev/next/archive indexes.
  - *SQLite models + `/data/media/`*: requires an authenticated upload endpoint or VPS cron + media backup strategy.

### 2. Event-date directory layout and strict date validation
- **Decision**: Store each edition at `src/app/ayer/library/<YYYY>/<MM>/<DD>/` where `<YYYY>/<MM>/<DD>` is the **date the depicted events occurred** (yesterday in `Europe/Madrid` when generated at 08:00 the next morning).
- **URL routes** (`src/app/ayer/urls.py`):
  - `/ayer/` — latest edition + reverse-chronological archive
  - `/ayer/<yyyy>/` — year archive (4-digit converter)
  - `/ayer/<yyyy>/<mm>/` — month archive (2-digit converter)
  - `/ayer/<yyyy>/<mm>/<dd>/` — edition detail page (2-digit converter)
  - `/ayer/<yyyy>/<mm>/<dd>/image/` — cached raw image response
- **Safety**: Validate `(year, month, day)` with `datetime.date(int(y), int(m), int(d))` and verify resolved file paths with `Path.resolve().is_relative_to(library_root)` so invalid dates, path traversal, and symlinks pointing outside the library always return 404.

### 3. `meta.toml` schema
- **Decision**: Define a clean, human-readable TOML format read with `tomllib`:
  ```toml
  title = "Short headline summarizing the day's collage"
  generated_at = "2026-12-14T07:05:12Z"
  image_model = "Nano Banana 3"
  agent_model = "Antigravity"
  image_aspect_ratio = "16:9"
  duration_seconds = 68
  cost_usd_estimated = 0.06
  tokens_estimated = 6500
  # Optional exact fields (override estimates when present):
  # cost_usd = 0.048
  # total_tokens = 5820
  image_prompt = """
  Full verbatim prompt passed to Nano Banana 3...
  """

  [[story]]
  headline = "Short headline of story 1"
  summary = "One to three sentences explaining what happened."
  visual = "Where and how this story appears in the illustration."
  source_name = "Reuters"
  source_url = "https://www.reuters.com/..."
  ```
- **Rationale**: Separating `summary` and optional `visual` lets visitors read the news and immediately spot each visual reference in the multi-story illustration. Only `http://` and `https://` `source_url` values are rendered as links (`urllib.parse.urlsplit` check). Supporting both `*_estimated` and exact fields mirrors `games/library.py` (`cost_usd` vs `cost_usd_estimated`) and future-proofs the schema if exact telemetry or an API runner is ever used later.

### 4. Image storage and serving (`image.webp` preferred over `image.png`)
- **Decision**: Support `IMAGE_FILES = (('image.webp', 'image/webp'), ('image.png', 'image/png'))` (first valid regular file inside the library wins), served from `/ayer/<YYYY>/<MM>/<DD>/image/` via `FileResponse` with `Cache-Control: public, max-age=86400` and `?v=<mtime>` in templates.
- **Compression during generation**: The daily generation skill converts Nano Banana 3's generated PNG to `image.webp` (quality ~85, max width ~1600px if larger) using `uvx --with pillow python ...`, falling back to copying `image.png` directly if conversion is unavailable. This adds **zero runtime dependencies** to `src/pyproject.toml` while keeping daily images ~120–200 KB (~55 MB/year).

### 5. Metrics measurement under Antigravity `/schedule`
- **Decision**: Because Antigravity does not expose per-turn token usage or billing figures to the agent inside the VM:
  - Record **exact wall-clock duration** (`duration_seconds`) by capturing shell timestamps (`date +%s`) at the start of news research and right after image generation/conversion completes.
  - Record **rough API-equivalent estimates** (`cost_usd_estimated`, `tokens_estimated`) calculated from published Dec 2026 rates (Nano Banana 3 1K/2K image price + rough `chars / 4` text token estimate) and label them in the UI with `~` and a brief note explaining they are API-equivalent estimates (matching `games/result.html`).

### 6. Reusable daily generation skill and Antigravity `/schedule` trigger
- **Decision**: Ship `.agents/skills/ayer-daily-edition/SKILL.md` containing the complete, repeatable procedure:
  1. Compute yesterday's date (`YYYY-MM-DD`) in `Europe/Madrid` (or accept an explicit date override for backfills/manual runs).
  2. Pull latest `origin/main` cleanly; if `src/app/ayer/library/<YYYY>/<MM>/<DD>/` already exists with an image and `meta.toml`, stop cleanly with no changes.
  3. Record start timestamp; run English web searches for yesterday's top global news across world affairs, science/space, technology/AI, culture/entertainment, and economy/markets; pick the **3–5 most significant stories** with reputable source URLs.
  4. Craft a cohesive, rich English illustration prompt weaving all 3–5 stories into one scene (editorial illustration style, minimal/no garbled text, tasteful symbolic treatment for sensitive or sad news, zero graphic/explicit imagery) and generate a `16:9` image via `generate_image`.
  5. Convert/save `image.webp` (or `image.png`) and write `meta.toml` with measured `duration_seconds` and estimated `cost_usd_estimated` / `tokens_estimated`.
  6. Run `uv run --project .. python manage.py validate_ayer --date <YYYY-MM-DD>` and `uv run --project .. python manage.py test ayer`.
  7. Commit and push directly to `main` (`git push origin main`), letting `.github/workflows/deploy.yml` run the full test suite and deploy to production.
- **Trigger setup**: After the app PR merges to `main`, create a recurring Antigravity cron trigger (`0 8 * * *`, `Europe/Madrid`, fresh conversation) instructing the agent to run the `ayer-daily-edition` skill. Keeping the instructions in the repo means workflow edits happen through normal PRs rather than editing opaque trigger prompts.

## Risks / Trade-offs

- **Git repository size grows slowly over time** → WebP compression keeps growth around ~55 MB/year (manageable for years); if it ever grows large, older years can be migrated to external storage behind the existing `/image/` view without breaking URLs.
- **Daily push to `main` triggers a full CI test & Docker rebuild (~2–3 min)** → Acceptable for a personal site; `deploy.sh` uses `docker compose up --wait` and retains the last 14 DB backups automatically.
- **Antigravity `/schedule` could miss a day (quota or transient failure)** → Missing dates degrade gracefully: archives list only existing editions and prev/next navigation skips gaps; missed days can be backfilled anytime by invoking `ayer-daily-edition` with an explicit date.
- **Concurrent pushes to `main` during the daily run** → The skill fetches and fast-forwards/rebases against `origin/main` before pushing, and fails safely if a push cannot be fast-forwarded rather than force-pushing.
- **Hallucinated news or broken source URLs** → The skill requires verifying each selected story from live search results and recording real `https://` source URLs, enforced structurally by `validate_ayer`.

## Migration Plan

1. Implement the `ayer` app, templates, `site-home` update, `validate_ayer` command, tests, and `.agents/skills/ayer-daily-edition/SKILL.md` on a feature branch (`feat/ayer-daily-news`) and merge via PR to `main`.
2. Confirm `.github/workflows/deploy.yml` passes and deploys the empty `/ayer/` section to `apps.zeneke.com`.
3. Run the `ayer-daily-edition` skill once manually to generate and publish the first live edition and verify the end-to-end rendering and deploy.
4. Register the recurring Antigravity cron trigger (`0 8 * * *`, `Europe/Madrid`).
5. **Rollback**: Pause/delete the Antigravity cron trigger and revert the PR commit on `main` (no database migrations to roll back).
