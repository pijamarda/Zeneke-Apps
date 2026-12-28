# Spec Delta

## ADDED Requirements

### Requirement: Lunar Lander ships with prompt v1
The gallery SHALL include a Lunar Lander game (folder `lunar-lander`). Its prompt v1 SHALL ask for one self-contained HTML file and list 26 numbered, checkable rules covering deliverable, playfield and controls, physics, terrain, collision and landing, camera, game flow, autopilot, polish and a test hook. It SHALL forbid external resources and browser storage, and SHALL require an original title and ship.

#### Scenario: Lunar Lander page after deploy
- **WHEN** a visitor opens `/games/lunar-lander/` right after this change is deployed
- **THEN** it shows prompt v1 with rules numbered 1 to 26 and no results yet

#### Scenario: Index lists three games
- **WHEN** a visitor opens `/games/` after this change is deployed
- **THEN** the page lists Arkanoid, Pac-Man and Lunar Lander, each linking to its own page

### Requirement: Lunar Lander prompt fixes the physics
The Lunar Lander prompt SHALL state the exact physics: a fixed 60 Hz tick, the order of the update within a tick, gravity, thrust, rotation speed and limit, fuel and burn rate, the ship's foot positions and the landing limits. A checker SHALL be able to compute the expected state after any number of ticks from these numbers alone.

#### Scenario: Free fall is computable
- **WHEN** a reader takes the prompt's constants and update order
- **THEN** they can compute the ship's vertical speed and height after 60 ticks of free fall without running any game

### Requirement: Lunar Lander prompt asks for a deterministic test hook
The Lunar Lander prompt SHALL require a `window.lander` object with `reset(seed)`, `place(ship)`, `step(ticks, input)`, `setAutopilot(on)` and `state()`, in a shape fixed by the prompt. After the first `reset` call, only `step` SHALL advance the simulation. The same seed SHALL always give the same terrain, pads and start.

#### Scenario: Hook is part of the prompt
- **WHEN** a visitor reads the Lunar Lander prompt v1
- **THEN** its last rule names `window.lander`, its five functions and every field of `state()` with its allowed values

### Requirement: Lunar Lander prompt asks for an autopilot
The Lunar Lander prompt SHALL require an autopilot that flies only through the player's controls (thrust, rotate left, rotate right) and the normal physics. It SHALL be able to land within the limits from the start of any seed. The prompt SHALL say that it will be tested on seeds the model is not told.

#### Scenario: Autopilot rule
- **WHEN** a visitor reads the Lunar Lander prompt v1
- **THEN** one rule asks the autopilot to land safely in at least 8 of 10 unseen seeds, using only the player's controls

### Requirement: Lunar Lander lists every plan model in batches
The Lunar Lander game SHALL ship a `runs.toml` with the same models and batch labels as Pac-Man: `b1` Haiku, `b2` Sonnet, `b3` Opus 4.x, `b4` Opus 5.x, `fable` for the Fable models only, and `g-low` and `g-high` for Gemini 4 through the Antigravity CLI.

#### Scenario: Plan batches never include Fable
- **WHEN** Fer runs `--list` for `lunar-lander` with any of `--batch b1` to `--batch b4`
- **THEN** no Fable model is listed

### Requirement: Result metrics are shown
When a result's evaluation records metrics, its card on the game and vendor pages and its result page SHALL show each metric as a badge with its label, value and total, for example "Autopilot 7/10". The badges SHALL be marked as automatic. A result with no metrics SHALL show no metric badge.

#### Scenario: Lander card shows the autopilot score
- **WHEN** a Lunar Lander result's evaluation records an autopilot metric of 7 out of 10
- **THEN** its card and its result page show "Autopilot 7/10"

#### Scenario: Older games are unchanged
- **WHEN** a visitor opens the Pac-Man game page
- **THEN** its cards show no metric badges
