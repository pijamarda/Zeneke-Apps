---
name: ayer-daily-edition
description: >-
  Generate and publish a daily illustrated news edition for Ayer (/ayer/) in
  Zeneke-Apps. Use for daily Antigravity Remote Automations (08:00 Europe/Madrid)
  or when manually generating or backfilling a specific date's edition.
---

# Ayer Daily Edition Generator

Generate one cohesive multi-story illustration of yesterday's top global and
Spanish news using Antigravity's built-in web search and `generate_image`
(Nano Banana 3), write `image.webp` (or `image.png`) and `meta.toml` under
`src/app/ayer/library/<YYYY>/<MM>/<DD>/`, validate it, and publish via a dated
`ayer/<YYYY-MM-DD>` pull request that GitHub Actions automatically validates,
squash-merges into `main`, and deploys to `apps.zeneke.com`.

## Inputs

- **Event date** (`YYYY-MM-DD`): defaults to **yesterday in `Europe/Madrid`**.
  If the user explicitly requests a different date (for a backfill or test),
  use that date instead.

## Steps

1. **Determine the target event date and sync `main`**:

   Compute yesterday's date in `Europe/Madrid`:
   ```sh
   python3 -c "import datetime, zoneinfo; d = datetime.datetime.now(zoneinfo.ZoneInfo('Europe/Madrid')).date() - datetime.timedelta(days=1); print(d.isoformat())"
   ```

   Ensure the repository is on an up-to-date, clean `main` branch:
   ```sh
   git fetch origin main
   git checkout main
   git pull --ff-only origin main
   ```

2. **Check idempotency**:

   Compute the target folder `src/app/ayer/library/<YYYY>/<MM>/<DD>/`.
   - If that folder already contains `meta.toml` and either `image.webp` or
     `image.png` (and no explicit overwrite was requested), **stop cleanly**
     without modifying files or committing, and report that the edition already
     exists.
   - Also check whether an open pull request already exists for branch
     `ayer/<YYYY-MM-DD>`:
     ```sh
     gh pr list --head "ayer/<YYYY-MM-DD>" --state open
     ```
     If an open PR already exists (and no explicit overwrite was requested),
     stop cleanly and report the existing PR URL.

3. **Record start timestamp**:

   Capture the Unix timestamp in seconds before starting web research:
   ```sh
   python3 -c "import time; print(int(time.time()))"
   ```

4. **Research yesterday's 3–5 biggest global and Spanish news stories**:

   - Run live web searches (`google_search`) targeting `<Month> <Day>, <Year>`
     across major world events, science/space, technology/AI, culture/cinema,
     economy/markets, and major sports/milestones.
   - Also run a dedicated search for **Spain's top headlines** on that date
     (searching in Spanish and/or English across reputable outlets such as
     `EFE`, `El País`, `RTVE`, `El Mundo`, `La Vanguardia`, or `Reuters Spain`).
   - Select **3 to 5 genuinely significant, verified stories** that occurred or
     broke on the target event date, including **at least 1 notable Spain
     story** whenever a significant Spanish event took place that day.
   - Write every story's fields and the illustration prompt **in English**
     (Spanish source URLs are fine when the story comes from a Spanish outlet).
   - For each story, record:
     - `headline` (concise English headline)
     - `summary` (1–3 crisp sentences in English)
     - `visual` (one sentence describing *where* and *how* the story appears in
       the illustration)
     - `source_name` (publication name, e.g. `Reuters`, `BBC`, `El País`, `RTVE`)
     - `source_url` (a real, verified `https://` URL from search results)

5. **Select the day's illustration style, compose the prompt, and generate the artwork**:

   - **Deterministic 3-style rotation**: Compute the canonical `image_style`
     from the target event date (`edition_date.toordinal() % 3`) using this
     fish- and bash-compatible command:
     ```sh
     python3 -c "import datetime, sys; d = datetime.date.fromisoformat(sys.argv[1]); print(('Risograph Screenprint', 'Ligne Claire Comic', 'Linocut Print')[d.toordinal() % 3])" "<YYYY-MM-DD>"
     ```
     This maps `0` → `Risograph Screenprint`, `1` → `Ligne Claire Comic`, and
     `2` → `Linocut Print` so consecutive calendar days always cycle cleanly
     across month and year boundaries.

   - **Style prompt recipes** (apply the selected style verbatim in medium,
     panel geometry, and contrast):
     - **`Risograph Screenprint`** (`toordinal() % 3 == 0`):
       4-color Risograph screenprint editorial montage on warm cream archival
       paper with tactile halftone dot grain and subtle overprint registration
       charm. Lay out the 3–5 stories in an asymmetrical Swiss rectangular grid
       with crisp off-white gutters separating each panel. Use deep charcoal or
       indigo key ink plus 2–3 vivid spot inks tailored to the day's mood (vary
       spot accents day to day, e.g. vermilion/teal/ochre, cobalt/coral/gold, or
       emerald/crimson/amber). Flat graphic shapes, bold contrast, no muddy
       airbrushed gradients.
     - **`Ligne Claire Comic`** (`toordinal() % 3 == 1`):
       Franco-Belgian *ligne claire* editorial comic montage set in bright,
       crisp daylight. Use uniform, clean black ink outlines of even weight,
       flat saturated cel colors, sharp architectural and object storytelling,
       and zero twilight gloom or soft hazy shading. Arrange the 3–5 stories in
       interlocking rectangular and inset comic panels separated by thin crisp
       white borders, varying the daylight color palette to fit each story.
     - **`Linocut Print`** (`toordinal() % 3 == 2`):
       Hand-carved linocut relief print editorial montage on stark ivory
       printmaking paper. Use bold carved black ink blockwork, visible gouge
       texture, dramatic black-and-white negative space, and dynamic diagonal
       panel cuts separating the 3–5 stories. Accent with 3 vivid flat spot
       colors tailored to the day's stories (vary the accents day to day, e.g.
       crimson/cobalt/ochre or teal/vermilion/mustard) for crisp visual pop.

   - **Anti-repetition rules**:
     - Anchor every panel in concrete, story-specific objects, interiors,
       landmarks, tools, or scenes rather than defaulting to generic
       neoclassical capitols, coastal bays, forests, or starry twilight skies.
     - Vary the accent spot colors across days to suit the news rather than
       reusing identical palettes.

   - **Tone & safety rules**:
     - Keep every scene tasteful and non-explicit.
     - Depict sad, tragic, or sensitive news (such as the passing of a notable
       person, disasters, or conflicts) **symbolically and respectfully** (for
       example, a warm spotlight on an empty director's chair or a quiet floral
       tribute), never with graphic violence or disturbing imagery.
     - Strictly forbid text overlays inside the artwork: **no text, words,
       letters, numbers, captions, speech bubbles, newspaper headlines, or
       watermarks**.

   - Generate the image with `generate_image` using `AspectRatio: "16:9"` and
     `ImageName: "ayer_<YYYY>_<MM>_<DD>"`.
   - Inspect the generated image with `view_file` to verify that the chosen
     style is clearly rendered, every selected story is visibly represented, and
     there is no garbled text, speech bubbles, or broken panels. Regenerate once
     if clearly broken.

6. **Save compressed image and measure elapsed time**:

   Create `src/app/ayer/library/<YYYY>/<MM>/<DD>/` and convert the generated
   image artifact to WebP (`quality=85`, max width 1600 px) using the
   preinstalled `python3` Pillow first (works offline inside Antigravity Remote
   Automations without touching PyPI):
   ```sh
   python3 -c "from PIL import Image; import sys; im = Image.open(sys.argv[1]); im.thumbnail((1600, 1600)); im.save(sys.argv[2], 'WEBP', quality=85, method=6)" "<artifact_image_path>" "src/app/ayer/library/<YYYY>/<MM>/<DD>/image.webp"
   ```
   If `python3` does not have Pillow installed, try `uvx --with pillow python -c ...`;
   if neither is available (for example, offline without Pillow), copy a PNG
   artifact directly to `src/app/ayer/library/<YYYY>/<MM>/<DD>/image.png`.

   Capture the end Unix timestamp and compute `duration_seconds = end - start`.

7. **Estimate rough API-equivalent cost and tokens, then write `meta.toml`**:

   Because Antigravity runs on account quota without exposing raw per-turn
   token telemetry, compute transparent rough estimates:
   - `tokens_estimated`: estimate total text tokens across search queries,
     summarized snippets, prompt drafting, and `meta.toml` output (roughly
     `chars / 4`, typically `4000`–`10000` tokens for a daily run).
   - `cost_usd_estimated`: published Dec 2026 API-equivalent rate for one
     Nano Banana 3 image (`$0.034` at 1K / `$0.050` at 2K) plus estimated text
     and thinking tokens (typically `$0.05`–`$0.08` total, rounded to 2–3
     decimals).

   Write `src/app/ayer/library/<YYYY>/<MM>/<DD>/meta.toml`, recording the exact
   canonical `image_style` printed in step 5:
   ```toml
   title = "Short cohesive title for the day's edition"
   generated_at = "<UTC ISO-8601 timestamp, e.g. 2026-12-14T07:05:12Z>"
   image_model = "Nano Banana 3"
   image_style = "<Risograph Screenprint | Ligne Claire Comic | Linocut Print>"
   agent_model = "Antigravity"
   image_aspect_ratio = "16:9"
   duration_seconds = 68
   cost_usd_estimated = 0.06
   tokens_estimated = 6500
   image_prompt = """
   <exact prompt passed to generate_image>
   """

   [[story]]
   headline = "..."
   summary = "..."
   visual = "..."
   source_name = "..."
   source_url = "https://..."
   ```

8. **Validate and test before publishing**:

   Run both commands from `src/app`:
   ```sh
   uv run --project .. python manage.py validate_ayer --date <YYYY-MM-DD>
   uv run --project .. python manage.py test ayer
   ```
   Fix any validation or test failures before committing.

9. **Push a dated branch and open a pull request for auto-merge & deploy**:

   Remote Automations run in a sandbox that blocks direct pushes to `main`
   (HTTP 403). Publish via branch `ayer/<YYYY-MM-DD>` and open a pull request
   against `main` — `.github/workflows/auto-merge-ayer.yml` automatically
   validates the scope and edition, squash-merges it into `main`, and triggers
   `.github/workflows/deploy.yml` to test and deploy to production:

   ```sh
   git checkout -b "ayer/<YYYY-MM-DD>"
   git add "src/app/ayer/library/<YYYY>/<MM>/<DD>/"
   git commit -m "feat(ayer): add <YYYY-MM-DD> daily edition"
   git push -u origin "ayer/<YYYY-MM-DD>"
   gh pr create --base main --head "ayer/<YYYY-MM-DD>" --title "feat(ayer): add <YYYY-MM-DD> daily edition" --body "Automated daily Ayer edition for <YYYY-MM-DD>."
   ```
   Do **not** force-push, and do **not** include any files outside
   `src/app/ayer/library/<YYYY>/<MM>/<DD>/` (the auto-merge workflow rejects PRs
   touching any other path).

10. **Report the outcome**:

    Summarize the event date, edition title, `image_style`, stories drawn,
    duration, estimated cost/tokens, branch name, PR URL, and target live URL
    (`https://apps.zeneke.com/ayer/<YYYY>/<MM>/<DD>/`).
