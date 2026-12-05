# game-evaluation Specification

## Purpose
Scores gallery results against their game's numbered rules without anyone playing them, using deterministic checks where possible and a fixed AI judge for the rest, so model comparisons need no manual scoring.

## Requirements

### Requirement: One command evaluates a game's results
An `evaluate_game_results <game>` command SHALL evaluate every result of that game that has no evaluation for its current prompt version. `--only <vendor>/<slug>` SHALL limit it to that result and may be repeated. `--force` SHALL evaluate again results that already have one. `--no-judge` SHALL run only the deterministic checks.

#### Scenario: Already evaluated results are skipped
- **WHEN** a game has three results and two already have an evaluation for the current prompt version
- **THEN** only the third is evaluated

#### Scenario: Unknown game
- **WHEN** the game folder or its `prompt.md` is missing
- **THEN** the command exits with an error and evaluates nothing

### Requirement: Evaluation works with or without a state hook
Static checks, the browser smoke test and the AI judge SHALL work on any result's HTML. State-based play-tests SHALL run only when the game exposes `window.gameState`. A missing hook SHALL NOT fail the evaluation, only the game's own rule that asks for it, if there is one.

#### Scenario: Existing Arkanoid result
- **WHEN** an Arkanoid result made before this change, with no `window.gameState`, is evaluated
- **THEN** it gets a full evaluation from static checks, the smoke test and the judge, with no play-tests

#### Scenario: Pac-Man result with the hook
- **WHEN** a Pac-Man result exposes `window.gameState`
- **THEN** the play-tests also run, and their results count toward the rules they cover

### Requirement: Static checks read the HTML
The evaluator SHALL check the game file for browser storage use (localStorage, sessionStorage, cookies, IndexedDB), external resources or network requests, Web Audio use and a canvas element, and record each finding with the matching code line.

#### Scenario: Storage use detected
- **WHEN** a game's code calls `localStorage.setItem`
- **THEN** the storage check fails, with the line that does it as evidence

### Requirement: Browser smoke test runs in the gallery sandbox
The evaluator SHALL load each game in a headless browser under the same sandbox policy the gallery serves it with, and record whether it loads without uncaught errors, whether the canvas draws something, and whether the picture changes after start and movement input. It SHALL save screenshots of the start screen, of play after input, and after the pause key.

#### Scenario: Game crashes on load
- **WHEN** a game throws an uncaught error while loading
- **THEN** the smoke test fails with the error message, and the automatic outcome is broken

#### Scenario: Game needs the network
- **WHEN** a game only works by loading an external script
- **THEN** the sandbox blocks it, as it would in the gallery, and the smoke test records the failure

### Requirement: An AI judge decides the remaining rules
For each result the evaluator SHALL run one fixed judge model, Opus 5.5 by default, with the prompt, the game file, the screenshots and every check result, and SHALL get back a pass or fail with evidence for each numbered rule. The judge SHALL run isolated and audited like a game run, with read-only access to a temp folder holding only those inputs. A contaminated or failed judge run SHALL leave the result without an evaluation.

#### Scenario: Judge gives evidence
- **WHEN** the judge decides a rule
- **THEN** its verdict names the code or screenshot that supports it

#### Scenario: Judge run fails
- **WHEN** the judge's reply cannot be parsed into one verdict per rule
- **THEN** the command reports it, writes no evaluation for that result, and goes on with the next

### Requirement: Deterministic checks win over the judge
When a deterministic check (static, smoke or play-test) covers a rule and gives a definite result, that result SHALL be the rule's verdict, whatever the judge said. The evaluation SHALL record which source decided each rule.

#### Scenario: Judge disagrees with a check
- **WHEN** the static check finds `localStorage` but the judge passes the no-storage rule
- **THEN** the rule is recorded as failed, decided by the static check

### Requirement: Verdicts are stored apart from manual notes
The evaluator SHALL write `evaluation.toml` next to the result's `meta.toml`. It holds the evaluator version, the date, the prompt version, the judge model and its cost, the number of rules met, an automatic outcome, and one entry per rule with pass or fail, deciding source and evidence. It SHALL NOT modify `meta.toml`.

#### Scenario: Manual values untouched
- **WHEN** a result's `meta.toml` already has `rules_met = 18` and a note, and the result is evaluated
- **THEN** `meta.toml` is unchanged and `evaluation.toml` holds the automatic score

### Requirement: Recorded failures are scored without a judge
A result recorded as a failed run, with no game file, SHALL be evaluated as meeting no rules, with the automatic outcome broken and the failure reason as evidence, without running the browser or the judge.

#### Scenario: Haiku ran out of tokens
- **WHEN** a result's `meta.toml` records that the run hit its output-token limit
- **THEN** its evaluation has 0 rules met and outcome broken, and no judge run is spent on it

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
