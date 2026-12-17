# ayer Specification

## Purpose

A public English-language daily illustrated news archive at `/ayer/` where each day's edition weaves yesterday's top global news stories into one AI-generated illustration, paired with descriptions of the drawn stories, the prompt, and generation metrics.

## Requirements

### Requirement: Editions come from files in the repository
The Ayer archive SHALL be built from a content folder in the repository laid out by event date as `<YYYY>/<MM>/<DD>/`, where each valid edition holds a `meta.toml` file and an image file (`image.webp` or `image.png`). Adding, editing or removing an edition SHALL need no database change, and folders missing either file or containing invalid TOML SHALL be ignored.

#### Scenario: New edition appears after deploy
- **WHEN** a folder `2026/12/13/` containing a valid `meta.toml` and `image.webp` is added to the content folder and deployed
- **THEN** `/ayer/2026/12/13/` renders that edition and `/ayer/` lists it

#### Scenario: Incomplete folder is ignored
- **WHEN** a folder `2026/12/12/` contains `meta.toml` but no `image.webp` or `image.png`
- **THEN** no archive page lists `2026/12/12` and `/ayer/2026/12/12/` returns 404

#### Scenario: Malformed metadata is ignored
- **WHEN** a folder `2026/12/11/` contains an image and a `meta.toml` with invalid TOML syntax
- **THEN** no archive page lists `2026/12/11` and `/ayer/2026/12/11/` returns 404

### Requirement: Date path segments are validated safely
Year, month and day URL segments SHALL match four-digit years, two-digit months and two-digit days forming a valid calendar date. Any invalid date, malformed segment, path traversal attempt, or symlink resolving outside the content folder SHALL return 404 without reading outside the content folder.

#### Scenario: Impossible calendar date
- **WHEN** a visitor requests `/ayer/2026/02/30/`
- **THEN** the response is 404

#### Scenario: Traversal attempt
- **WHEN** a visitor requests `/ayer/2026/12/..%2F..%2F/` or a segment starting with a dot
- **THEN** the response is 404

#### Scenario: Image symlink escaping the library
- **WHEN** an edition's `image.webp` is a symlink pointing outside the content folder
- **THEN** that file is rejected as absent and the edition image URL returns 404

### Requirement: The section is public and in English
Every page under `/ayer/` and every edition image SHALL be reachable without signing in. All Ayer page headings, navigation labels, archive labels, prompt controls and metric labels SHALL be rendered in English.

#### Scenario: Anonymous visitor opens Ayer
- **WHEN** a signed-out visitor opens `/ayer/`, `/ayer/2026/`, `/ayer/2026/12/`, `/ayer/2026/12/13/` or `/ayer/2026/12/13/image/`
- **THEN** each responds with 200 and no redirect to sign-in

#### Scenario: English interface copy
- **WHEN** a visitor opens `/ayer/` or an edition page
- **THEN** the Ayer UI labels (such as "Latest edition", "Archive", "Stories drawn", "Prompt", "Copy prompt", "Cost", "Duration" and "Tokens") appear in English

### Requirement: Index page features the latest edition and lists the archive
`/ayer/` SHALL feature the most recent valid edition prominently with its date, title, artwork and link to its full edition page, followed by an archive listing editions in reverse chronological order grouped or filterable by year and month. When no editions exist, `/ayer/` SHALL render an empty-state message with status 200.

#### Scenario: Index with multiple editions
- **WHEN** editions exist for `2026-12-12` and `2026-12-13` and a visitor opens `/ayer/`
- **THEN** `2026-12-13` is featured as the latest edition and the archive lists `2026-12-13` before `2026-12-12`, linking to `/ayer/2026/12/13/` and `/ayer/2026/12/12/`

#### Scenario: Index with no editions yet
- **WHEN** the content folder contains no valid editions and a visitor opens `/ayer/`
- **THEN** the response is 200 and displays a message stating that no editions have been published yet

### Requirement: Year and month archive pages filter editions
`/ayer/<YYYY>/` SHALL list all valid editions in that year in reverse chronological order with links to each month and edition. `/ayer/<YYYY>/<MM>/` SHALL list all valid editions in that month in reverse chronological order. A year or month with no valid editions SHALL return 404.

#### Scenario: Year archive lists months and editions
- **WHEN** editions exist in `2026/11/30` and `2026/12/13` and a visitor opens `/ayer/2026/`
- **THEN** both editions are listed newest first and the page links to `/ayer/2026/12/` and `/ayer/2026/11/`

#### Scenario: Month with no editions
- **WHEN** no editions exist for `2026/05` and a visitor opens `/ayer/2026/05/`
- **THEN** the response is 404

### Requirement: Edition page displays the artwork, drawn stories and navigation
`/ayer/<YYYY>/<MM>/<DD>/` SHALL display the event date, edition title, full artwork, previous and next edition links when adjacent editions exist, and the list of depicted stories underneath the image. Each story entry SHALL show its headline, its summary describing the news and where it appears in the illustration, and a source link when a valid HTTP or HTTPS URL is provided.

#### Scenario: Edition with multiple drawn stories
- **WHEN** an edition's `meta.toml` lists four stories with titles, summaries, visual hints and HTTPS source URLs
- **THEN** the edition page displays the artwork above all four stories with each headline, description and clickable source link

#### Scenario: Previous and next navigation across editions
- **WHEN** editions exist for `2026-12-11`, `2026-12-13` and `2026-12-14` and a visitor opens `/ayer/2026/12/13/`
- **THEN** the page links to `2026-12-11` as the previous edition and `2026-12-14` as the next edition

#### Scenario: Unsafe source URL is not linked
- **WHEN** a story entry contains a `source_url` using a non-HTTP(S) scheme such as `javascript:`
- **THEN** the story text renders without an anchor link to that URL

### Requirement: Edition page shows the image prompt collapsed by default
When an edition's `meta.toml` includes an `image_prompt`, the edition page SHALL render it verbatim inside a section that starts collapsed, with its heading and a "Copy prompt" button always visible. Clicking the header SHALL expand or collapse the prompt, and clicking "Copy prompt" SHALL copy the full prompt text while keeping the section collapsed.

#### Scenario: Prompt starts collapsed with copy control
- **WHEN** a visitor opens an edition page whose `meta.toml` includes `image_prompt`
- **THEN** the prompt section starts collapsed, the "Copy prompt" button is visible, and the full prompt text is present verbatim inside the collapsible container

#### Scenario: Edition without a prompt
- **WHEN** an edition's `meta.toml` omits `image_prompt`
- **THEN** the prompt section is omitted and the page still renders

### Requirement: Edition page displays generation metrics
When present in `meta.toml`, the edition page SHALL display generation metrics including the image model, research/agent model, exact duration formatted in seconds or minutes and seconds, cost in USD, and token count. Estimated values (`cost_usd_estimated`, `tokens_estimated`) SHALL be prefixed with `~` and labelled as estimates; measured values (`cost_usd`, `total_tokens`) SHALL take precedence over estimates; missing metrics SHALL be omitted rather than shown as zero.

#### Scenario: Estimated cost and tokens with measured duration
- **WHEN** an edition's `meta.toml` records `duration_seconds = 74`, `cost_usd_estimated = 0.06`, `tokens_estimated = 6500`, and `image_model = "Nano Banana 3"`
- **THEN** the edition page displays `1 min 14 s`, `~$0.06` marked as estimated, `~6,500` marked as estimated, and `Nano Banana 3`

#### Scenario: Measured cost wins over estimate
- **WHEN** an edition's `meta.toml` records both `cost_usd = 0.048` and `cost_usd_estimated = 0.06`
- **THEN** the edition page displays `$0.05` without the estimate marker

#### Scenario: Missing metrics omitted
- **WHEN** an edition's `meta.toml` records no cost or token fields
- **THEN** no cost or token row is shown on the edition page

### Requirement: Edition image has its own public cached URL
`/ayer/<YYYY>/<MM>/<DD>/image/` SHALL serve the edition's image file with a `Cache-Control` header to any visitor without requiring sign-in. When both `image.webp` and `image.png` exist, `image.webp` SHALL win and be served as `image/webp`; otherwise `image.png` SHALL be served as `image/png`.

#### Scenario: WebP image wins over PNG
- **WHEN** an edition folder contains both `image.webp` and `image.png` and `/ayer/2026/12/13/image/` is requested
- **THEN** the response is 200 with content type `image/webp` and a `Cache-Control` header

#### Scenario: PNG fallback
- **WHEN** an edition folder contains only `image.png` and `/ayer/2026/12/13/image/` is requested
- **THEN** the response is 200 with content type `image/png` and a `Cache-Control` header

### Requirement: Every level links back up and is reachable from navigation
Every page below `/ayer/` SHALL show breadcrumbs linking to each parent level (`/ayer/`, year, month as applicable), and the shared site navigation bar SHALL include a link to `/ayer/` visible to all visitors.

#### Scenario: Breadcrumbs on an edition page
- **WHEN** a visitor opens `/ayer/2026/12/13/`
- **THEN** breadcrumbs link to `/ayer/`, `/ayer/2026/` and `/ayer/2026/12/`

#### Scenario: Navbar link visible to anonymous visitor
- **WHEN** an anonymous visitor opens any page on the site
- **THEN** the navigation bar includes an "Ayer" link pointing to `/ayer/`

### Requirement: Editions can be validated before publishing
A `validate_ayer` management command SHALL verify either all editions in the library or a specific `--date YYYY-MM-DD` edition. It SHALL check that the date folder is valid, an image file exists inside the library, `meta.toml` parses cleanly with required fields (`title`, `image_prompt`, and at least one story with `headline` and `summary`), any `source_url` uses `http` or `https`, and numeric metrics are non-negative. It SHALL exit zero when valid and non-zero listing every error when invalid.

#### Scenario: Valid edition passes validation
- **WHEN** `validate_ayer --date 2026-12-13` runs on a complete, well-formed edition folder
- **THEN** the command prints a pass summary and exits with status 0

#### Scenario: Invalid edition fails validation
- **WHEN** `validate_ayer --date 2026-12-13` runs on a folder missing its image or with an empty `stories` list
- **THEN** the command reports the specific missing or invalid fields and exits non-zero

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
