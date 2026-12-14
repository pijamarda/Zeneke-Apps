## MODIFIED Requirements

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
