# Spec Delta

## ADDED Requirements

### Requirement: Editions optionally record and display an illustration style
When an edition's `meta.toml` includes a non-empty `image_style` string, Ayer SHALL display it as a badge on the latest edition feature and archive cards and as a `Style` row under generation details on the edition page. Omitting `image_style` SHALL remain valid for backward compatibility, with no style badge or row rendered, while `validate_ayer` SHALL reject a non-string or blank `image_style` value.

#### Scenario: Edition with image_style shows badge and detail row
- **WHEN** an edition's `meta.toml` sets `image_style = "Risograph Screenprint"`
- **THEN** `/ayer/`, its year and month archive cards, and `/ayer/<YYYY>/<MM>/<DD>/` display `Risograph Screenprint`, with a `Style` row under generation details on the edition page

#### Scenario: Edition omitting image_style remains valid and clean
- **WHEN** an older edition's `meta.toml` omits `image_style`
- **THEN** `validate_ayer` passes and the index, archive cards, and edition page render without a style badge or `Style` row

#### Scenario: Blank or non-string image_style fails validation
- **WHEN** `validate_ayer` runs on an edition whose `meta.toml` sets `image_style = "   "` or `image_style = 123`
- **THEN** the command reports that `image_style` must be a non-empty string and exits non-zero

## MODIFIED Requirements

### Requirement: Automated daily generation workflow is documented as a reusable agent skill
The repository SHALL include a reusable Antigravity skill for daily Remote Automations targeting yesterday in `Europe/Madrid` that skips existing editions or open PRs, researches 3–5 global and Spanish stories in English, generates one tasteful multi-story Nano Banana 3 illustration using a deterministic 3-style rotation, saves `image.webp` and `meta.toml` (recording `image_style`), validates and tests the edition, and opens an `ayer/<YYYY-MM-DD>` pull request for auto-merge.

#### Scenario: Existing edition is skipped idempotently
- **WHEN** the daily scheduled run executes for a date whose `src/app/ayer/library/<YYYY>/<MM>/<DD>/` folder already contains a valid edition or has an open `ayer/<YYYY-MM-DD>` pull request
- **THEN** the procedure leaves existing files unchanged and opens no duplicate pull request

#### Scenario: Sensitive news depicted tastefully
- **WHEN** one of yesterday's top stories involves a death, disaster or conflict
- **THEN** the skill directs the agent to represent it symbolically and respectfully without graphic or explicit imagery

#### Scenario: Spanish news is checked alongside global headlines
- **WHEN** the daily scheduled run researches stories for the target date
- **THEN** the skill directs the agent to search Spanish headlines as well as global news and include at least one notable Spain story among the 3–5 stories, written and illustrated in English

#### Scenario: Illustration style rotates deterministically by event date
- **WHEN** the daily scheduled run prepares an illustration for a target event date
- **THEN** the skill maps `edition_date.toordinal() % 3` to `0` → `Risograph Screenprint`, `1` → `Ligne Claire Comic`, and `2` → `Linocut Print`, applies that style's panel layout and medium recipe, and writes the chosen style label to `image_style` in `meta.toml`

#### Scenario: Prompts avoid repetitive visual templates
- **WHEN** the daily scheduled run composes an illustration prompt
- **THEN** the skill directs the agent to vary spot-color accents across days, depict story-specific settings rather than defaulting to generic twilight capitols, coastal bays, or starry skies, and keep the artwork free of text, letters, numbers, or watermarks
