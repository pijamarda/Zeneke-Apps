# Spec Delta

## ADDED Requirements

### Requirement: The browser is installed on first use
Before evaluating any result, the evaluator SHALL check that the headless browser starts. When Playwright is installed but its Chromium is missing, it SHALL install Chromium once, say so in its output, and check again. This SHALL apply to a full evaluation and to `--screenshots-only`.

#### Scenario: New computer
- **WHEN** Fer runs `evaluate_game_results lunar-lander` on a computer where Chromium was never downloaded
- **THEN** the command installs Chromium, says that it does, and then evaluates every result with the browser checks

#### Scenario: Browser already there
- **WHEN** the browser starts on the first try
- **THEN** nothing is installed

### Requirement: A full evaluation needs the browser
When the browser still can't start after the install attempt, a full evaluation SHALL stop before evaluating any result, with an error that names the install commands, and SHALL write nothing and run no judge. With `--no-browser`, the evaluator SHALL NOT check, install or start the browser, and SHALL evaluate with every browser check skipped.

#### Scenario: Install fails
- **WHEN** Chromium can't be installed, for example with no network
- **THEN** the command exits with an error naming the install commands, no `evaluation.toml` is written and no judge runs

#### Scenario: Evaluating without a browser on purpose
- **WHEN** Fer runs the command with `--no-browser`
- **THEN** results are evaluated from the static checks and the judge, with the browser checks skipped, as before this change
