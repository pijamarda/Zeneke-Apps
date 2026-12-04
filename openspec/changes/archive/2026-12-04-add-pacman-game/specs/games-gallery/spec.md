# Spec Delta

## ADDED Requirements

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
