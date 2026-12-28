# Spec Delta

## ADDED Requirements

### Requirement: Play-test suite is chosen per game
The evaluator SHALL run only the play-test suite that a game's `game.toml` names with `play_tests`. When `play_tests` is missing, it SHALL run the `window.gameState` suite as before. An unknown suite name SHALL stop the evaluation with an error naming the file.

#### Scenario: Existing games are unaffected
- **WHEN** Fer evaluates a Pac-Man or Arkanoid result after this change
- **THEN** the same checks run with the same results as before

#### Scenario: Unknown suite
- **WHEN** a game's `game.toml` sets `play_tests = "tetris"` and no such suite exists
- **THEN** `evaluate_game_results` exits with an error that names that `game.toml`

### Requirement: Lander suite checks the hook and controls
The `lander` suite SHALL check that `window.lander` exposes every function and that `state()` has every field with an allowed value. Before any call that freezes the game, reading only `state()`, it SHALL check with real keys that start input leads to playing, that P pauses and resumes, and that holding thrust slows the fall.

#### Scenario: Missing hook
- **WHEN** a lander result has no `window.lander`
- **THEN** the hook check fails, and every other lander play-test is skipped, because none of them can read the game's state

### Requirement: Lander suite checks the physics to the number
Through the hook, the `lander` suite SHALL place the ship in open air and compare its state after a fixed number of ticks with what the prompt's constants give. It SHALL do this for free fall, full thrust, rotation and its limit, and fuel burn, within a 1% tolerance. Each mismatch SHALL be recorded with the expected and actual values.

#### Scenario: Wrong gravity
- **WHEN** a game falls at 9.8 m/s² instead of the prompt's gravity
- **THEN** the physics check fails with the expected and actual vertical speed after 60 ticks

### Requirement: Lander suite checks the terrain and landing limits
The `lander` suite SHALL check that the same seed gives the same terrain, pads and start, and that different seeds differ. It SHALL check that there are three flat pads with the widths and multipliers the prompt gives, and that each round starts where the prompt says. It SHALL place the ship just above a pad to check that a slow, level touchdown lands, and that a too-fast, too-tilted or off-pad touchdown crashes.

#### Scenario: Hard landing
- **WHEN** the ship is placed just above a pad, falling faster than the speed limit
- **THEN** the game must report a crash, or the landing check fails

### Requirement: Lander suite scores the autopilot
The `lander` suite SHALL fly the autopilot from the start of each of 10 fixed seeds, for at most 120 simulated seconds each. It SHALL count the safe landings. A run SHALL count as a crash when the ship's speed changes by more per tick than gravity and full thrust allow, or when fuel goes up. The check SHALL pass at 8 or more landings, and the evidence SHALL list each seed's outcome.

#### Scenario: Autopilot score
- **WHEN** the autopilot lands on 7 of the 10 seeds
- **THEN** the autopilot check fails with evidence listing each seed, and the metric records 7 out of 10

#### Scenario: Teleporting autopilot
- **WHEN** an autopilot sets the ship's speed directly instead of thrusting
- **THEN** that seed counts as a crash, with the tick where the speed jumped as evidence

### Requirement: Evaluations record metrics
The evaluator SHALL record the metrics a play-test suite produces, each with an id, a label, a value and a total. It SHALL write them to `evaluation.toml` next to the rule verdicts. Metrics SHALL be written whenever the evaluation is, also with `--no-judge`. Metrics SHALL NOT change `rules_met`, which counts rules only.

#### Scenario: Metric written
- **WHEN** a lander result is evaluated
- **THEN** its `evaluation.toml` holds an `autopilot` metric with its value, a total of 10 and the label "Autopilot"
