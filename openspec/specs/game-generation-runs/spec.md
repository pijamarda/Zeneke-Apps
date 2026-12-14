# game-generation-runs Specification

## Purpose

Lets the owner generate gallery results by running a game's prompt against a configured list of AI models from one command (Claude Code or the Antigravity CLI), with every run isolated from other results, audited, measured the same way, and saved in the games library layout.

## Requirements

### Requirement: Each game lists its models in runs.toml
A game folder MAY contain `runs.toml`. It SHALL hold a `[defaults]` table and one `[[run]]` entry per model, each with a CLI model id, a vendor folder, a model slug and optionally a runner, a display name and a batch label. A run SHALL inherit any field it does not set from `[defaults]`. Supported runners SHALL be `claude` (Claude Code) and `agy` (Antigravity CLI).

#### Scenario: Run inherits defaults
- **WHEN** `[defaults]` sets `runner = "claude"` and `vendor = "anthropic"` and a `[[run]]` sets only `model`, `slug` and `name`
- **THEN** that run uses the claude runner and saves to `<game>/anthropic/<slug>/`

#### Scenario: Run overrides the runner
- **WHEN** a `[[run]]` sets `runner = "agy"` and `vendor = "google"`
- **THEN** that run uses the agy runner and saves to `<game>/google/<slug>/`

#### Scenario: Invalid config is rejected before any run
- **WHEN** `runs.toml` cannot be parsed, a run lacks `model` or `slug`, a vendor or slug is not a valid gallery slug, two runs share the same vendor and slug, or a run names an unsupported runner
- **THEN** the command exits with an error naming the problem and starts no model

### Requirement: Choosing which runs to execute
The command SHALL take a game name and run every listed model that has no result yet. `--batch <label>` SHALL limit it to runs with that batch label. `--only <slug>` SHALL limit it to that slug and may be repeated. `--list` SHALL print the selected runs and whether each has a result, without running any.

#### Scenario: Batch selection
- **WHEN** Fer runs the command for `arkanoid` with `--batch b1`
- **THEN** only runs labelled `b1` are considered

#### Scenario: Unknown game
- **WHEN** the game folder or its `prompt.md` or `runs.toml` is missing
- **THEN** the command exits with an error and runs nothing

### Requirement: Existing results are kept unless forced
A selected run whose result folder already contains `index.html`, or a `meta.toml` recording a failed run, SHALL be skipped and reported as skipped. With `--force` it SHALL be run again, and its files SHALL be replaced only if the new run succeeds or, when the old result was itself a recorded failure, if the new run fails because of the model.

#### Scenario: Resuming an interrupted batch
- **WHEN** a batch of five stopped after three results and the same command is run again
- **THEN** the three existing results are skipped and only the remaining two are run

#### Scenario: Forced rerun fails
- **WHEN** `--force` is given for a model with a result and the new run fails
- **THEN** the old `index.html` and `meta.toml` are left unchanged

#### Scenario: Recorded failure is not retried by default
- **WHEN** a model's folder holds a recorded failure and the same batch is run again without `--force`
- **THEN** that model is skipped

### Requirement: Each run is isolated in an empty folder
Each run SHALL start the agent in a new, empty temporary folder outside the repository, with the prompt passed directly rather than as a file there. The temp folder SHALL be deleted after the run unless the run was rejected.

#### Scenario: Agent starts with nothing to read
- **WHEN** a run starts
- **THEN** its working folder is empty and is not inside the repository

### Requirement: The agent can only use file tools inside its folder
The agent SHALL be limited to reading, writing and editing files in its temp folder, and permission requests SHALL be refused rather than asked. For the claude runner, the agent SHALL be offered only those tools and SHALL NOT load the owner's personal settings, CLAUDE.md memory, plugins, skills, hooks or MCP servers. For the agy runner, which cannot remove tools or skip the owner's configuration, the run SHALL use a permission mode that approves only edits inside the folder, with the terminal sandbox on, and SHALL run with its own temporary home folder holding only the owner's sign-in and CLI settings, so that no conversation history, memory, rules, skills or MCP servers from the owner's home reach it.

#### Scenario: Command tool unavailable
- **WHEN** a claude-run agent tries to run a shell command
- **THEN** no such tool is available and nothing runs

#### Scenario: Command refused for agy
- **WHEN** an agy-run agent tries to run a shell command
- **THEN** the request is refused without asking and the audit rejects the run

#### Scenario: Read outside the folder is refused
- **WHEN** the agent asks to read a file outside its temp folder
- **THEN** the request is refused

#### Scenario: agy run cannot see earlier runs
- **WHEN** an agy run starts after other agy conversations on the same machine
- **THEN** its home folder holds no summaries, notes or memory of them, and it is deleted after the run

### Requirement: Every run is audited after it finishes
The command SHALL record every tool call the agent makes. A run SHALL be rejected as contaminated if any call used a tool other than read, write or edit, named a path that resolves outside its temp folder (including through `..` or a symlink), or if the runner reports any refused action. For the agy runner, a path inside the runner's own folder for this run's conversation SHALL count as inside. A rejected run SHALL NOT be written to the library.

#### Scenario: Clean run
- **WHEN** every tool call named a path inside the temp folder
- **THEN** the run is accepted

#### Scenario: Peeking attempt
- **WHEN** any tool call named a path outside the temp folder, even if it was refused
- **THEN** the run is reported as contaminated, nothing is written to the library, and its log and temp folder are kept for inspection

#### Scenario: Refused action reported by agy
- **WHEN** the agy result lists a denied action
- **THEN** the run is reported as contaminated

### Requirement: The game file is saved in the library layout
For an accepted run, the command SHALL copy the agent's `index.html` to `<game>/<vendor>/<slug>/index.html`, creating missing folders. If the agent wrote no `index.html` but its final reply contains exactly one complete HTML document, that document SHALL be saved instead and the delivery recorded as from the reply. Otherwise the run SHALL fail and nothing SHALL be written.

#### Scenario: Agent wrote the file
- **WHEN** an accepted run leaves `index.html` in its temp folder
- **THEN** that file is copied byte for byte to the result folder

#### Scenario: No game produced
- **WHEN** an accepted run leaves no `index.html` and its reply has no single HTML document
- **THEN** the run is reported as failed and the library is unchanged

### Requirement: meta.toml records the run's measurements
For each saved result the command SHALL write `meta.toml` with the display name, run date, the game's current `prompt_version`, the runner and its version, the requested model id, how the game was delivered, any extra files the agent created, and the measurements the runner reports: API time in seconds, output tokens, number of turns, and where available thinking tokens, cost and the served model id. It SHALL NOT set `outcome`, `rules_met` or `note`.

#### Scenario: Measurements written
- **WHEN** a run is accepted
- **THEN** `meta.toml` parses as TOML and the gallery shows the result with its name, date and an unknown outcome

#### Scenario: Different model served
- **WHEN** the runner reports a served model different from the requested one
- **THEN** both ids are written and the command prints a warning

#### Scenario: agy measurements
- **WHEN** an agy run is accepted
- **THEN** `meta.toml` has `api_seconds` from the model's response steps, `output_tokens`, `thinking_tokens` and `turns`, and no `cost_usd`, `served_model` or `max_output_tokens`

### Requirement: Runs are measured under the same limits
Every run SHALL use the same per-run time limit, and every run of a runner that supports one SHALL use the same output-token limit, taken from `[defaults]` unless a run overrides them; the limits applied SHALL be written to `meta.toml`. A run that hits the time limit SHALL be stopped and recorded as a model failure.

#### Scenario: Run times out
- **WHEN** a run exceeds its time limit
- **THEN** the agent process is stopped, the run is recorded as a failed result with the reason "time limit", and the batch continues

#### Scenario: Runner without an output cap
- **WHEN** an agy run is saved
- **THEN** `meta.toml` records its time limit and no output-token limit

### Requirement: A failing runner stops the batch
If the runner fails for a reason outside the model's work, such as a usage limit, an authentication failure, an unknown model, a runner that cannot start, or any error not known to be caused by the model, the command SHALL report it, leave the library unchanged for that model, and not start the remaining runs. The command SHALL exit non-zero.

#### Scenario: Usage limit mid-batch
- **WHEN** the third of five runs fails because the plan's usage limit was reached
- **THEN** results one and two are kept, runs four and five are not started, and the summary says how to resume

#### Scenario: Unrecognised runner error
- **WHEN** a run ends with a runner error whose message matches no known model failure
- **THEN** it is treated as an infrastructure error and the batch stops

### Requirement: The command ends with a summary
After the last run, the command SHALL print one line per selected run: saved, recorded as broken, skipped, failed or contaminated, with API time and output tokens for saved and broken runs, the failure reason for broken runs, and the path of the kept log for broken, failed or contaminated runs. The command SHALL exit non-zero only when a run failed for an infrastructure reason or was contaminated.

#### Scenario: Mixed batch
- **WHEN** a batch saves two models, skips one and rejects one
- **THEN** the summary lists all four with their status

#### Scenario: Batch with a broken model
- **WHEN** a batch saves one model and records another as broken
- **THEN** the summary lists both, and the command exits zero

### Requirement: Model failures are recorded and the batch continues
When an accepted run fails because of the model (its response exceeded the output-token limit, it hit the time limit, or it delivered no HTML), the command SHALL write `<game>/<vendor>/<slug>/meta.toml` with `outcome = "broken"`, a `failure` reason, and the same measurements as a saved run, write no `index.html`, and go on with the next run.

#### Scenario: Output limit hit
- **WHEN** the first of two runs ends with "exceeded the 64000 output token maximum"
- **THEN** its folder gets a `meta.toml` with outcome broken, the reason and its token count, and the second run starts

#### Scenario: Contaminated run is not recorded
- **WHEN** a run is contaminated
- **THEN** no failure record is written and the batch stops, as before
