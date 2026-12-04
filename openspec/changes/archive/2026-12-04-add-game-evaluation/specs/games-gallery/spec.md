# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
