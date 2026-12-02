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
- **WHEN** a model folder has notes but no game file
- **THEN** no page lists it and its URL returns 404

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
A game page SHALL show the game's current prompt as plain text with its version, and every result grouped by vendor, each linking to its result page and showing its model name and outcome.

#### Scenario: Prompt shown verbatim
- **WHEN** a visitor opens `/games/arkanoid/`
- **THEN** the page shows the full Arkanoid prompt text exactly as stored, and its version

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
