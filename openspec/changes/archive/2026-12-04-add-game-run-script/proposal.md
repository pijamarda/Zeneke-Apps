# Proposal

## Why

Gallery results are made by hand today: open each model, paste `prompt.md`, wait, copy the HTML into the right folder, then dig timings out of `~/.claude/projects/*.jsonl`. Doing this for a dozen models per game is slow. It is also easy to get wrong: in the first round, Sonnet 5.5 read Sonnet 5's result because the run happened inside the repo, and every run then had to be redone. A command that runs a list of models the same way every time, each one isolated and measured, makes results quicker to produce and fair to compare.

## What Changes

- A new `runs.toml` file in each game folder, next to `prompt.md`. It lists the models to run, one `[[run]]` block each (CLI model id, vendor folder, model slug, display name, optional batch label), plus a `[defaults]` section.
- A new command, run locally on Fer's machine with the Claude subscription already signed in to Claude Code: `python manage.py run_game_models <game> [--batch B] [--only SLUG] [--force]`. For each selected model it:
  - runs Claude Code non-interactively in a fresh empty temp folder outside the repo, as an agent that can only Read, Write and Edit files inside that folder (option B, chosen 2026-12-03), with Fer's own settings, CLAUDE.md, plugins and MCP servers turned off;
  - audits the recorded tool calls and rejects the run if any of them touched a path outside the temp folder;
  - copies `index.html` into `library/<game>/<vendor>/<slug>/` and writes `meta.toml` with the name, date, prompt version, and measured API time, output tokens, turns, cost and served model;
  - skips models that already have a result unless `--force` is given, so running the command again resumes an interrupted batch.
- `outcome`, `rules_met` and `note` are still filled in by Fer after playing the game. The script never guesses them.
- The library README gains a section on generating results with the command.
- Out of scope for now: other CLIs (opencode, Codex, Gemini), although `runner` is a field from the start; running the agent inside Docker; repeat runs and medians; showing the new measurements on the site.

## Capabilities

### New Capabilities
- `game-generation-runs`: running a game's prompt against a configured list of models from the command line, isolating each run, auditing it, and writing its result and measurements into the games library.

### Modified Capabilities
None. The gallery already ignores unknown `meta.toml` fields and extra files in a game folder, so the site behaves the same.

## Impact

- New code in the `games` Django app: a management command plus a small runner module, with tests that fake the `claude` CLI (CI never calls a real model).
- New `runs.toml` for Arkanoid.
- `src/app/games/library/README.md` updated.
- Run logs go to a git-ignored folder, so `.gitignore` gains one entry.
- No new Python dependency (`tomllib`, `subprocess`, `tempfile` and `json` are stdlib). At run time it needs the `claude` CLI installed and signed in on the machine running it. CI and the VPS are unaffected.
- Runs use Fer's subscription usage. Fable models also bill usage credits.
