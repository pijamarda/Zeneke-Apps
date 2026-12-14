# Proposal

## Why

Fer now has a Google AI Pro subscription, which includes the Antigravity CLI (`agy`) and its Gemini models. The games benchmark only runs Anthropic models through `claude -p`. Running Gemini through `agy -p` the same way, in the same isolated temp folder, with the same audit and the same measurements, puts Google results in the gallery next to Anthropic's and keeps the comparison fair.

## What Changes

- `runs.toml` accepts `runner = "agy"` next to `runner = "claude"`. A `[[run]]` sets it with `vendor = "google"`, so results land in `<game>/google/<model-id-without-dots>/`.
- `run_game_models` runs `agy -p` for those entries, non-interactively, in a new empty temp folder outside the repo, logging `--output-format stream-json`. New option `--agy-bin` (or `$GAMES_AGY_BIN`).
- Isolation, as close to the claude runner as `agy` allows:
  - Same temp folder rule (layer 1).
  - `agy` has no flag to remove tools or to skip the owner's settings, rules, skills or MCP servers. Instead the run uses `--mode accept-edits` (edits inside the workspace are approved; commands, web, MCP and writes outside are not), `--sandbox`, and `--disable-slash-commands`. In print mode anything that needs approval is refused automatically ("soft-denied").
  - The audit is stricter to make up for it: any tool call other than read, write or edit, any path outside the folder, and any refused action make the run contaminated. Paths under the run's own conversation folder in `~/.gemini` are allowed, since that holds only this run's agent notes.
  - Before the first `agy` run the command warns if global rules, MCP servers or skills are set up on the machine, since they may load.
- `meta.toml` for an `agy` run records API time as the sum of the model's response steps, output and thinking tokens, and turns. `agy` reports no cost and no served-model id, and has no output-token cap, so those fields are left out.
- `arkanoid` and `pacman` get a `google` batch with a Gemini entry.

Out of scope: running Claude models through `agy`, effort settings beyond what the model id already names, Docker isolation, judging with `agy`.

## Capabilities

### Modified Capabilities
- `game-generation-runs`: second runner (`agy`); isolation and audit rules per runner; meta fields per runner.

## Impact

- `games/runner.py`, `run_game_models` command, tests with a fake `agy` script (CI never calls a real model).
- `runs.toml` for arkanoid and pacman; library README.
- No new dependency. At run time it needs `agy` installed and signed in on Fer's machine; uses the Google AI Pro quota.
