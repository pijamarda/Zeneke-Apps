# Design

## Context

See `proposal.md` for motivation. Today, `.agents/skills/ayer-daily-edition/SKILL.md` instructs the daily Remote Automation to generate a single open-ended editorial panorama, and `src/app/ayer/library.py` parses `meta.toml` without a style field. Five historical editions (`2026-12-12` through `2026-12-16`) already live in `src/app/ayer/library/` without `image_style` and must remain untouched. The app is entirely file-backed (no database models) and deploys automatically when PRs merge to `main`.

## Goals / Non-Goals

**Goals:**
- Rotate daily illustrations deterministically across three distinct, high-contrast panel styles (**Risograph Screenprint**, **Ligne Claire Comic**, **Linocut Print**) keyed by event date.
- Provide clear, reusable prompt recipes and anti-repetition guardrails in `.agents/skills/ayer-daily-edition/SKILL.md` so consecutive editions differ sharply in medium, panel geometry, lighting, and color accents.
- Record optional `image_style` in `meta.toml`, validate it when present in `validate_ayer`, and render it on the index hero, archive cards, and edition generation details.

**Non-Goals:**
- Regenerating or editing existing editions (`2026-12-12` through `2026-12-16`).
- Adding style-based archive filters, database tables, or new Python dependencies.
- Modifying `.github/workflows/auto-merge-ayer.yml` or `.github/workflows/deploy.yml` (the existing workflows already validate `meta.toml` and deploy merges to `main`).

## Decisions

### 1. Deterministic date-to-style mapping via `edition_date.toordinal() % 3`

Map the event date's Gregorian ordinal modulo 3 to one of three canonical style names:

| `edition_date.toordinal() % 3` | Canonical `image_style` | Core visual language |
| --- | --- | --- |
| `0` | `Risograph Screenprint` | 4-color halftone dot grain on cream paper; asymmetrical rectangular Swiss grid with crisp gutters; deep dark key ink + 2–3 vivid spot inks |
| `1` | `Ligne Claire Comic` | Bright daylight flat saturated colors; uniform crisp black ink outlines; interlocking Franco-Belgian comic panels with thin white borders |
| `2` | `Linocut Print` | Hand-carved black ink blockwork on stark ivory paper; dynamic diagonal panel cuts; dramatic black/white negative space + 3 vivid spot colors |

`.agents/skills/ayer-daily-edition/SKILL.md` computes the style with a single fish- and bash-compatible command:
```sh
python3 -c "import datetime, sys; d = datetime.date.fromisoformat(sys.argv[1]); print(('Risograph Screenprint', 'Ligne Claire Comic', 'Linocut Print')[d.toordinal() % 3])" "<YYYY-MM-DD>"
```

- **Why `toordinal() % 3`**: Every consecutive calendar day advances the cycle by 1 without ever repeating across month or year boundaries (unlike `day % 3`, which repeats on the 31st → 1st). It is also stateless and reproducible for backfills or retries.
- **Alternative considered**: Inspecting the previous edition's `meta.toml` to pick the "next" style. Rejected because backfilling an older date or skipping a day would shift the sequence and couple runs to repository history.

### 2. Style prompt recipes and anti-repetition rules in `SKILL.md`

Replace the single *New Yorker* twilight-panorama description in step 5 of `.agents/skills/ayer-daily-edition/SKILL.md` with:
- A dedicated **Style selection** step right before prompt drafting using the one-liner above.
- Three concise, concrete prompt recipes (one per style) specifying:
  - Medium texture & paper/ground (Risograph halftone grain on warm cream paper; flat daylight *ligne claire* ink & cel color; hand-carved linocut relief on stark ivory paper).
  - Panel geometry matching the day's 3–5 stories (asymmetrical rectangular Swiss grid with crisp cream gutters; interlocking comic panels with thin white borders; dynamic diagonal carved panel cuts).
  - High-contrast color discipline (vary the 2–3 vivid spot-color accents across days to fit each day's stories rather than repeating the same palette).
- **Anti-repetition guardrails**: build each panel around concrete, story-specific subjects, landmarks, and objects rather than falling back to generic neoclassical capitols, bays, forests, or starry twilight skies.
- **Retained rules**: `AspectRatio: "16:9"`, `ImageName: "ayer_<YYYY>_<MM>_<DD>"`, strict no-text/letters/numbers/speech-bubbles/watermarks rule, symbolic and respectful handling of deaths/disasters/conflicts, and mandatory `view_file` quality inspection (with one retry if garbled text or visual defects appear).

### 3. Backward-compatible optional `image_style` field

- **Parsing (`src/app/ayer/library.py`)**: Add `image_style: str = ''` to `Edition` and populate it in `_load_edition` via `_str_or(meta.get('image_style'))`.
- **Validation (`validate_edition_dir`)**: When `'image_style' in meta`, verify `isinstance(val, str) and bool(val.strip())`; otherwise record `f'{rel}: "image_style" must be a non-empty string'`. When absent, validation succeeds without warning.
  - **Why open-ended string instead of a closed allowlist**: Keeps validation decoupled from future style additions, renames, or deliberate one-off manual experiments while still catching malformed or blank TOML values.
- **Templates**:
  - `src/app/templates/ayer/index.html`: In the latest edition badge row, render `<span class="badge text-bg-dark border border-secondary-subtle"><i class="bi bi-palette me-1"></i>{{ latest.image_style }}</span>` when `latest.image_style` is present.
  - `src/app/templates/ayer/_edition_card.html`: In the archive card badge row (shared by index, year, and month archive views), render the same badge when `edition.image_style` is present.
  - `src/app/templates/ayer/edition.html`: In **Generation details** (`<dl>`), render `<dt class="col-sm-3">Style</dt><dd class="col-sm-9">{{ edition.image_style }}</dd>` right after `Image model` when `edition.image_style` is present.

## Risks / Trade-offs

- [Comic and Risograph styles can tempt the image model to add speech bubbles, captions, or poster typography] → Each recipe and the shared rules explicitly ban text, words, letters, numbers, speech bubbles, and watermarks, and `SKILL.md` keeps the `view_file` inspection + single-retry safeguard.
- [Older editions omit `image_style`] → Optional parsing, optional validation, and `{% if ...image_style %}` template guards ensure existing editions (`2026-12-12`–`2026-12-16`) remain valid and render cleanly without empty badges or rows.
- [Extra badge on archive cards could wrap on narrow screens] → Both `index.html` and `_edition_card.html` already use `d-flex flex-wrap gap-1`, so badges wrap cleanly.
- [Open-ended string validation does not catch typos in `image_style`] → `SKILL.md` prints the exact canonical string via Python so the agent copies it directly into `meta.toml`.

## Migration Plan

1. Merge the feature branch PR to `main`; `.github/workflows/deploy.yml` runs the Django test suite and deploys automatically.
2. Leave `src/app/ayer/library/2026/12/12` through `2026/12/16` untouched.
3. The next daily Remote Automation run pulls `main`, follows the updated `.agents/skills/ayer-daily-edition/SKILL.md`, and publishes the first rotated-style edition with `image_style` recorded in `meta.toml`.
4. **Rollback**: Reverting the PR removes the UI badge/row and restores the previous skill prompt; any editions already published with `image_style` in `meta.toml` remain valid because `_load_edition` and `validate_edition_dir` ignore unknown keys.
