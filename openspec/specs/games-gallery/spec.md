# games-gallery Specification

## Purpose
A public section at `/games/` for comparing how different AI models build the same simple game in one shot from one shared prompt, with every result playable in a sandbox and every URL level browsable.

## Requirements

### Requirement: Games and results come from files in the repository
The gallery SHALL be built from a content folder in the repository: one folder per game holding its prompt, and inside it one folder per vendor and one per model holding that model's game file and optional notes. Adding, changing or removing a result SHALL need no database change.

#### Scenario: New result appears after deploy
- **WHEN** a folder `arkanoid/anthropic/opus-5.5/` with a game file is added to the content folder and deployed
- **THEN** `/games/arkanoid/anthropic/opus-5.5/` shows that game and the Arkanoid page lists it

#### Scenario: Folder without a game file is ignored
- **WHEN** a model folder has notes but no game file, and the notes do not record a failed run
- **THEN** no page lists it and its URL returns 404

#### Scenario: Recorded failure is listed
- **WHEN** a model folder has no game file but its `meta.toml` records a failed run
- **THEN** the game page lists it as broken, and its result page shows the failure reason instead of a game

### Requirement: Path segments are safe slugs
Game, vendor and model segments SHALL contain only lowercase letters, digits, dots and hyphens, and SHALL NOT start with a dot. Any other segment, and any segment that does not match an existing folder, SHALL return 404 without reading outside the content folder.

#### Scenario: Model slug with a dot
- **WHEN** a visitor opens `/games/tetris/anthropic/sonnet-5.5/` and that folder exists
- **THEN** the result page is shown

#### Scenario: Traversal attempt
- **WHEN** a visitor requests a URL whose segment is `..` or starts with a dot, including when written with encoded slashes (`%2F..%2F`)
- **THEN** the response is 404

#### Scenario: Unknown game
- **WHEN** a visitor opens `/games/pong/` and there is no `pong` folder
- **THEN** the response is 404

### Requirement: The section is public
Every page of the gallery and every game file SHALL be reachable without signing in.

#### Scenario: Anonymous visitor
- **WHEN** a signed-out visitor opens `/games/`, a game page, a vendor page, a result page or a raw game file
- **THEN** each responds with 200 and no redirect to sign-in

### Requirement: Games index
`/games/` SHALL list every game that has a prompt, showing its name and how many results it has, each linking to the game page.

#### Scenario: Index lists Arkanoid
- **WHEN** a visitor opens `/games/` and only the Arkanoid game exists, with no results
- **THEN** the page lists Arkanoid with zero results and a link to `/games/arkanoid/`

### Requirement: Game page shows the prompt and all results
A game page SHALL show the game's current prompt as plain text with its version, and every result grouped by vendor, each linking to its result page and showing its model name and outcome. The prompt text SHALL be in a section that starts collapsed, with its title, version and copy button always visible, so the results are the first thing on the page. The visitor SHALL be able to expand and collapse it, and copy it while it is collapsed.

#### Scenario: Prompt shown verbatim
- **WHEN** a visitor opens `/games/arkanoid/`
- **THEN** the page holds the full Arkanoid prompt text exactly as stored, and its version

#### Scenario: Prompt starts collapsed
- **WHEN** a visitor opens `/games/arkanoid/`
- **THEN** the prompt title, version and copy button are visible, the prompt text is hidden, and the results follow right after the prompt header

#### Scenario: Expanding the prompt
- **WHEN** the visitor clicks the prompt header
- **THEN** the full prompt text is shown, and clicking it again hides it

#### Scenario: Copying a collapsed prompt
- **WHEN** the prompt is collapsed and the visitor clicks "Copiar prompt"
- **THEN** the full prompt text is copied to the clipboard and the prompt stays collapsed

#### Scenario: Results grouped by vendor
- **WHEN** Arkanoid has results from `anthropic/opus-5.5`, `anthropic/sonnet-5.5` and `openai/gpt-x`
- **THEN** the page shows an Anthropic group with two results and an OpenAI group with one, each group linking to its vendor page

#### Scenario: Game with no results yet
- **WHEN** a game has a prompt but no results
- **THEN** the page shows the prompt and a message that there are no results yet

### Requirement: Vendor page filters a game's results
`/games/<game>/<vendor>/` SHALL show only that vendor's results for the game. A vendor folder with no valid results SHALL return 404.

#### Scenario: Only Anthropic results
- **WHEN** a visitor opens `/games/arkanoid/anthropic/`
- **THEN** only Anthropic results for Arkanoid are listed

### Requirement: Result page lets the visitor play and read the notes
A result page SHALL show the game in a sandboxed frame, with the model name, vendor, date run, prompt version, outcome, rules met and the free-text note when present. Missing notes SHALL fall back to the model folder name and leave the other fields out.

#### Scenario: Result with full notes
- **WHEN** a visitor opens a result whose notes give the name "Opus 5.5", a date, prompt v1, outcome "worked first try" and 18 of 20 rules
- **THEN** the page shows the playable game and all of those details

#### Scenario: Result without notes
- **WHEN** a result folder has a game file but no notes
- **THEN** the page shows the game with the folder name as its title

#### Scenario: Result made with an older prompt
- **WHEN** a result's prompt version differs from the game's current prompt version
- **THEN** the result page and the lists mark that result as made with an older prompt

### Requirement: Outcome values
A result's outcome SHALL be one of: worked first try, worked with fixes, broken. Any other or missing value SHALL be shown as unknown.

#### Scenario: Unrecognised outcome
- **WHEN** a result's notes give an outcome that is not one of the three values
- **THEN** the result is shown with an unknown outcome and the page still renders

### Requirement: Generated games run sandboxed
The raw game file SHALL be served with a Content-Security-Policy that sandboxes it with scripts allowed and without same-origin rights, and that blocks network requests. The result page SHALL frame it with the same sandbox. The game SHALL NOT be able to read the site's cookies or storage, or call the site with the visitor's session.

#### Scenario: Raw file headers
- **WHEN** the raw game file for a result is requested
- **THEN** the response is HTML with a CSP containing `sandbox allow-scripts` and no `allow-same-origin`, and `connect-src 'none'`

#### Scenario: Raw file opened directly
- **WHEN** a visitor opens the raw game URL in its own tab
- **THEN** the game runs, but in an opaque origin with no access to the site's cookies

#### Scenario: Frame attribute
- **WHEN** a result page is rendered
- **THEN** its game frame has a `sandbox` attribute that includes `allow-scripts` and not `allow-same-origin`

### Requirement: Only the site itself can frame a game
The raw game file SHALL allow framing by pages of the same site only. Every other page of the site SHALL keep refusing to be framed.

#### Scenario: Game framed by the result page
- **WHEN** the result page frames the raw game file
- **THEN** the raw file's response allows same-origin framing

#### Scenario: Gallery pages not frameable
- **WHEN** `/games/` or a result page is requested
- **THEN** the response still refuses framing (`X-Frame-Options: DENY`)

### Requirement: Every level links back up
Every gallery page below `/games/` SHALL show breadcrumbs linking to each parent level, and the result page SHALL link to the raw game file so it can be opened full screen.

#### Scenario: Breadcrumbs on a result page
- **WHEN** a visitor opens `/games/arkanoid/anthropic/opus-5.5/`
- **THEN** it links to `/games/`, `/games/arkanoid/` and `/games/arkanoid/anthropic/`

### Requirement: Arkanoid ships with prompt v1
The gallery SHALL include an Arkanoid game whose prompt v1 asks for one self-contained HTML file and lists 20 numbered, checkable rules covering deliverable, playfield and controls, physics, bricks and levels, power-ups, game flow and polish. It SHALL forbid external resources and browser storage, so results work inside the sandbox.

#### Scenario: Arkanoid page after deploy
- **WHEN** a visitor opens `/games/arkanoid/` right after this change is deployed
- **THEN** it shows prompt v1 with rules numbered 1 to 20 and no results yet

### Requirement: Pac-Man ships with prompt v1
The gallery SHALL include a Pac-Man game (folder `pacman`) whose prompt v1 asks for one self-contained HTML file and lists 25 numbered, checkable rules covering deliverable, playfield and controls, maze movement, enemies and their modes, game flow, polish and a test hook. It SHALL forbid external resources and browser storage, and SHALL require an original name, characters and maze.

#### Scenario: Pac-Man page after deploy
- **WHEN** a visitor opens `/games/pacman/` right after this change is deployed
- **THEN** it shows prompt v1 with rules numbered 1 to 25 and no results yet

#### Scenario: Index lists both games
- **WHEN** a visitor opens `/games/` after this change is deployed
- **THEN** the page lists Arkanoid and Pac-Man, each linking to its own page

### Requirement: Pac-Man prompt asks for a state hook
The Pac-Man prompt SHALL require each game to expose its live state as a read-only `window.gameState` object, in a shape fixed by the prompt: screen, score, high score, lives, level, dots left, the hero's tile and direction, and four enemies with their tiles and modes.

#### Scenario: Hook is part of the prompt
- **WHEN** a visitor reads the Pac-Man prompt v1
- **THEN** its last rule names `window.gameState` and lists every field with its allowed values

### Requirement: Pac-Man lists every plan model in batches
The Pac-Man game SHALL ship a `runs.toml` that lists every non-Fable Claude model, grouped by batch label: `b1` Haiku, `b2` Sonnet, `b3` Opus 4.x and `b4` Opus 5.x. Fable models SHALL only appear under the `fable` batch label, so no plan batch uses extra usage credits.

#### Scenario: Running one family
- **WHEN** Fer runs the command for `pacman` with `--batch b3`
- **THEN** only Opus 4.8, Opus 4.7 and Opus 4.6 are considered

#### Scenario: Plan batches never include Fable
- **WHEN** Fer runs `--list` for `pacman` with any of `--batch b1` to `--batch b4`
- **THEN** no Fable model is listed

### Requirement: Automatic evaluation fills in missing manual values
When a result has an `evaluation.toml`, the gallery SHALL use its outcome and rules met wherever `meta.toml` gives none, and SHALL mark those values as automatic. Values written in `meta.toml` SHALL always win.

#### Scenario: Only an automatic score
- **WHEN** a result's `meta.toml` has no `rules_met` and its evaluation says 19 of 25
- **THEN** the lists and the result page show 19 of 25, marked as automatic

#### Scenario: Partial evaluation gives no score
- **WHEN** an evaluation left some rules undecided (it ran without the judge)
- **THEN** the gallery shows no automatic rules met for that result, only its automatic outcome

#### Scenario: Manual score wins
- **WHEN** `meta.toml` has `rules_met = 20` and the evaluation says 18
- **THEN** the gallery shows 20, without the automatic mark

### Requirement: Result page lists failed rules
When a result has an evaluation, its result page SHALL list each failed rule by number with the evidence recorded for it.

#### Scenario: Two failed rules
- **WHEN** an evaluation fails rules 13 and 20
- **THEN** the result page lists rules 13 and 20 with their evidence

### Requirement: A recorded failure has no playable game
The play URL of a result recorded as a failed run SHALL return 404, and its result page SHALL show no game frame.

#### Scenario: Play URL of a failure
- **WHEN** a visitor opens the play URL of a recorded failure
- **THEN** the response is 404

### Requirement: Results show what they cost
When `meta.toml` records `cost_usd`, the result card and the result page SHALL show it as the API-price cost in dollars. The result page SHALL also show `output_tokens` and `api_seconds` when recorded, and the judge's `judge_cost_usd` from `evaluation.toml` as a separate evaluation cost. A result without a cost (added by hand) SHALL show none, not zero.

#### Scenario: A generated result
- **WHEN** a result's `meta.toml` has `cost_usd = 0.14586373`, `output_tokens = 95665` and `api_seconds = 404`
- **THEN** its card shows `$0.15`, and its result page shows `$0.15`, 95665 output tokens and `6 min 44 s`

#### Scenario: A result added by hand
- **WHEN** a result's `meta.toml` has no `cost_usd`
- **THEN** neither its card nor its result page shows a cost

#### Scenario: An estimated cost
- **WHEN** a result's `meta.toml` has no `cost_usd` but has `cost_usd_estimated = 2.12`
- **THEN** its card and result page show `~$2.12`, and the result page says it is an estimate
- **AND** a measured `cost_usd` always wins over an estimate

### Requirement: A result's picture comes from its folder
A result's picture SHALL be its folder's `cover.png` when present, otherwise its `screenshot.png`, otherwise none. A file that is not a regular file inside the content folder SHALL count as absent.

#### Scenario: Hand-made cover wins
- **WHEN** a result folder holds both `cover.png` and `screenshot.png`
- **THEN** the gallery uses `cover.png`

#### Scenario: Only the automatic screenshot
- **WHEN** a result folder holds only `screenshot.png`
- **THEN** the gallery uses `screenshot.png`

#### Scenario: Picture pointing outside the library
- **WHEN** `cover.png` is a symlink to a file outside the content folder
- **THEN** it is ignored, and `screenshot.png` is used if present

### Requirement: The picture has its own public URL
`/games/<game>/<vendor>/<model>/picture/` SHALL return the result's picture as `image/png` to any visitor, signed in or not, with a cache lifetime. A result with no picture, and an unknown result, SHALL return 404.

#### Scenario: Anonymous visitor loads a picture
- **WHEN** a signed-out visitor requests the picture URL of a result that has a screenshot
- **THEN** the response is 200 with content type `image/png` and a `Cache-Control` header

#### Scenario: Result without a picture
- **WHEN** the picture URL of a result with no `cover.png` or `screenshot.png` is requested
- **THEN** the response is 404

### Requirement: Result cards show the picture
Each result card on the game and vendor pages SHALL show the result's picture above its name and badges, in a frame with a fixed portrait ratio, scaled to fit without cropping, and loaded lazily. A result with no picture SHALL show a placeholder of the same size, so the cards in a row line up.

#### Scenario: Card with a screenshot
- **WHEN** a visitor opens `/games/arkanoid/` and a result has a `screenshot.png`
- **THEN** its card shows that picture from the result's picture URL, with the model name as its alt text

#### Scenario: Broken result
- **WHEN** a result records a failed run and has no picture
- **THEN** its card shows the placeholder in place of the picture, and the rest of the card is unchanged
