# Spec Delta

## ADDED Requirements

### Requirement: The start screen is kept as the result's screenshot
When the browser smoke test captures the start screen, the evaluator SHALL save it as `screenshot.png` in the result folder, replacing any earlier one. The picture SHALL show only the game's canvas when the page has one, and the whole viewport otherwise. It SHALL be saved even when the judge then fails. When the browser checks are skipped, an existing screenshot SHALL be left as it is.

#### Scenario: Evaluated game gets a screenshot
- **WHEN** a result with a working canvas game is evaluated with Playwright installed
- **THEN** its folder holds a `screenshot.png` of the start screen, the size of the canvas as drawn on the page

#### Scenario: Game without a canvas
- **WHEN** a result draws its game with DOM elements and has no canvas
- **THEN** `screenshot.png` holds the whole viewport

#### Scenario: Judge fails after the browser step
- **WHEN** the browser checks capture the start screen and the judge run then fails
- **THEN** `screenshot.png` is saved and the result has no new evaluation

#### Scenario: Playwright not installed
- **WHEN** the evaluator runs without Playwright and the result already has a `screenshot.png`
- **THEN** that file is unchanged

### Requirement: A hand-made cover is never overwritten
The evaluator SHALL NOT write, move or delete a result's `cover.png`.

#### Scenario: Result with a hand-made cover is evaluated again
- **WHEN** a result folder holds `cover.png` and is evaluated with `--force`
- **THEN** `cover.png` is byte-for-byte unchanged, and `screenshot.png` is refreshed

### Requirement: Screenshots can be refreshed without an evaluation
`evaluate_game_results <game> --screenshots-only` SHALL run only the browser smoke test for each result that has a game file and save its screenshot. It SHALL NOT run the judge or write `evaluation.toml`. Without `--force` it SHALL skip results that already have a `screenshot.png`. `--only` SHALL limit it as in a full evaluation. Without Playwright it SHALL exit with an error that says how to install it.

#### Scenario: Backfill existing results
- **WHEN** `--screenshots-only` runs on a game whose results have evaluations but no screenshots
- **THEN** every result with a game file gets a `screenshot.png`, and every `evaluation.toml` is unchanged

#### Scenario: Recorded failure is skipped
- **WHEN** `--screenshots-only` runs and a result records a failed run with no game file
- **THEN** that result is skipped and gets no screenshot

#### Scenario: Existing screenshot without force
- **WHEN** `--screenshots-only` runs without `--force` and a result already has a `screenshot.png`
- **THEN** that result is skipped

#### Scenario: Browser missing
- **WHEN** `--screenshots-only` runs and Playwright or its Chromium is not installed
- **THEN** the command exits with an error naming the install commands, and writes nothing
