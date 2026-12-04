# Design

## Context

The games library (`src/app/games/library/`) is read from files on each request. `games/library.py` reads `game.toml`, `prompt.md` and each model's `index.html` and `meta.toml`, and ignores any other file. Results so far were produced by hand in Claude Code on Fer's WSL machine. We learned three things from that:

- Runs inside the repo can read other models' results. Runs must happen in an empty folder outside it.
- In an empty folder, models tried to publish a claude.ai Artifact instead of writing `index.html`.
- The default 32k output cap made some models stop and continue, which skews time and tokens. The cap must be set explicitly and be the same for every run.

Fer runs Claude Code with a Claude subscription (OAuth), not an API key. `claude --bare` only accepts an API key, so it can't be used. Checked against Claude Code 2.1.335 `--help`: `-p`, `--model`, `--tools`, `--allowedTools`, `--permission-mode dontAsk`, `--restricted` (no code-running tools, ignores user/project/local settings files, confines file tools to the working folders), `--strict-mcp-config`, `--disable-slash-commands`, `--no-session-persistence`, `--append-system-prompt` and `--output-format stream-json --verbose`. The binary also reads `CLAUDE_CODE_MAX_OUTPUT_TOKENS`, `CLAUDE_CODE_DISABLE_CLAUDE_MDS`, `CLAUDE_CODE_DISABLE_AUTO_MEMORY` and `CLAUDE_CODE_DISABLE_ARTIFACT`. The last three don't appear in `--help`, so task 2.1 checks them before we rely on them.

## Goals / Non-Goals

**Goals:**
- One command turns `runs.toml` into results in the existing library layout.
- Isolation that can be proven afterwards, not just trusted.
- Every run under the same conditions, measured the same way.
- Testable in CI without calling a model.

**Non-Goals:**
- Running the command on the VPS or in CI.
- Docker isolation (Fer chose layers 1 to 4 on 2026-12-03).
- Runners other than `claude`. The config and code leave room for them.
- Judging the game (`outcome`, `rules_met`).
- Displaying the new `meta.toml` fields on the site.

## Decisions

### A Django management command in the games app

`python manage.py run_game_models arkanoid --batch b1`, run from `src/app` as `uv run --project .. python manage.py run_game_models ...`, the same way the README already runs `runserver`. The command reuses the library path and slug rules from `games/library.py`. Its pure logic (config parsing, selection, audit, `meta.toml` writing) lives in `games/runner.py`, so the existing `manage.py test` in CI covers it.

Alternative considered: a standalone `scripts/run_games.py`. It would be simpler to call, but it would duplicate the slug rules and library path, and CI doesn't run tests outside Django apps.

### runs.toml beside prompt.md, TOML not JSON or YAML

This matches `game.toml` and `meta.toml`, needs no extra dependency, and allows comments. It is kept separate from `game.toml` so that what the site shows stays apart from what the command runs. Shape:

```toml
[defaults]
runner = "claude"
vendor = "anthropic"
max_output_tokens = 64000
timeout_minutes = 45

[[run]]
model = "claude-sonnet-5-5"
slug  = "sonnet-5.5"
name  = "Sonnet 5.5"
batch = "b1"
```

Slugs are checked with the same rule the site uses, so a result can never land somewhere the site won't list it.

### Option B: agentic run with file tools only

The agent works in its temp folder and can read back and fix its own `index.html`, which matches how the hand-made results were produced. The invocation, built as an argument list (no shell), looks like this:

```
claude -p --model <id>
  --restricted --tools Read,Write,Edit
  --allowedTools "Read(./**)" "Write(./**)" "Edit(./**)"
  --permission-mode dontAsk
  --strict-mcp-config --disable-slash-commands --no-session-persistence
  --append-system-prompt "Save the complete game as index.html in the current folder."
  --output-format stream-json --verbose
```

- `cwd` is the temp folder. The prompt is sent on stdin, untouched.
- `env` adds `CLAUDE_CODE_MAX_OUTPUT_TOKENS`, `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`, `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` and `CLAUDE_CODE_DISABLE_ARTIFACT=1`. `HOME` is not changed, so the OAuth sign-in still works.
- Claude Code's default system prompt is kept, as in the hand-made runs. The one appended line only says where to save, because `prompt.md` asks for "a reply" and the script needs a file.
- No `--fallback-model`, so a busy model fails rather than quietly switching to another.

Alternative considered: option A, tools off and HTML pulled from the reply. It is a cleaner one-shot, but it wouldn't match the hand-made results. It survives only as the fallback for when no file was written.

### Isolation in four layers, the last one proving the others worked

1. The temp folder comes from `tempfile.mkdtemp(prefix="game-run-")` in the system temp folder. It is never inside the repo, and the command refuses to run if it resolves inside the repo.
2. The agent only has Read, Write and Edit (`--restricted`, `--tools`). It has no Bash, Glob, Grep, LS, WebFetch, WebSearch, Task or Artifact.
3. Permissions are limited to `./**` with `dontAsk`, so anything else is refused, and `--restricted` confines the file tools to the working folder. Settings files, CLAUDE.md, auto-memory, MCP servers and skills are all off.
4. The audit. The `stream-json` log is parsed after the run, and every `tool_use` block is checked. The tool name must be Read, Write or Edit. `file_path` (or any path-like input) is resolved against the temp folder with symlinks followed, and must stay inside it. A call that was refused still counts as contaminated, because the attempt itself is the problem. The `system` init event is also checked: it lists the tools and MCP servers that were loaded, and anything unexpected rejects the run.

Layer 4 is what makes "no peeking" something we can check. If a Claude Code update loosens layer 2 or 3, the audit catches it instead of letting a run quietly reach the gallery.

### Results, logs and failure handling

- Each run's raw `stream-json` log is written to `src/app/games/run-logs/<game>/<vendor>-<slug>-<timestamp>.jsonl`, which is git-ignored and outside `library/`, so it is never served or committed. The log path is printed in the summary.
- On an accepted run, `index.html` is written to a temp name in the result folder and then renamed into place, with `meta.toml` written the same way. This means a forced rerun that fails never leaves a half-written result.
- `meta.toml` gets the fields from the spec. The measurements come from the final `result` event: `duration_api_ms` becomes `api_seconds`, `usage.output_tokens` becomes `output_tokens`, `num_turns` becomes `turns`, and `total_cost_usd` becomes `cost_usd`. `served_model` comes from `modelUsage`. Hand-written fields (`outcome`, `rules_met`, `note`) are never written. On a forced rerun they are dropped, since they described the old game.
- A non-zero exit, or a `result` event with `is_error`, stops the batch. A timeout (`subprocess.run(timeout=...)`) kills the process group and also stops the batch, because the next model would probably hit the same problem.

### Runners as a small interface

`runner = "claude"` maps to a function that builds the argument list and environment and parses its log into a common result (tool calls, final text, measurements). Adding opencode later means writing another such function. Nothing else changes.

### Checked on Claude Code 2.1.335 (task 2.1)

Checked in a cloud session with Claude Code 2.1.335, signed in:

- The full invocation above is accepted. The init event reports `tools: ["Edit","Read","Write"]`, `mcp_servers: []`, `slash_commands: []`, `skills: []` and `permissionMode: "dontAsk"`.
- A Write to `./index.html` goes through under `dontAsk`. The agent reports the path as absolute inside the temp folder, which the audit accepts.
- A Read of `/etc/hostname` is refused with "outside ...; --restricted confines the file tools to the working directory". The `tool_use` still appears in the log, so the audit sees the attempt.
- `--restricted` on its own already stops `CLAUDE.md` loading, from the working folder, a parent folder and `~/.claude/`. Without it, a parent `CLAUDE.md` and a user `CLAUDE.md` were both read. `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` is kept as a second guard.
- The `result` event carries `duration_api_ms`, `num_turns`, `total_cost_usd`, `usage.output_tokens` and `modelUsage`, as parsed.
- An end-to-end run of the command with Haiku 5.5 on a tiny test prompt saved `index.html` and `meta.toml` and removed the temp folder.
- The audit needs one refinement: a run with no init event (for example one that failed or timed out before starting) is not called contaminated just for that, but a run with no init event is never saved.

## Risks / Trade-offs

- [Undocumented env vars or flags change in a Claude Code update] → Task 2.1 checks each one on the installed version, and the audit rejects runs if isolation silently weakens. `runner_version` is saved with every result.
- [`--restricted` + `dontAsk` refuses the Write the agent needs] → The `./**` allow rules cover the temp folder. If the smoke run shows Write still refused, `acceptEdits` limited to `./**` is the fallback, and the audit still applies.
- [The agent answers in text instead of writing a file] → The single-HTML-document fallback saves it with `delivery = "reply"`. Two or more documents, or none, means the run fails.
- [Usage limits partway through a batch] → The batch stops on the first runner error, and rerunning the same command resumes it.
- [Long or costly runs (Opus 4.6 took about 20 minutes, and Fable bills credits)] → Per-run timeout, `--list` to preview the batch, and batches kept small.
- [A single run is a noisy measurement] → This is accepted for now. Repeat runs and medians are a later change.
- [Default system prompt includes the date and the platform] → This is the same as the hand-made runs, and it is the same across models in a batch.

## Migration Plan

Nothing to migrate. Existing hand-made results are untouched. Rerun them with `--force` only if Fer wants them redone by the command.

## Open Questions

- The default `max_output_tokens` value (64000 proposed). It can be tuned in `runs.toml` without changing code.
