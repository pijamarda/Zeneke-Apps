# Design

## What `agy` offers (checked 2026-12-14 against Google's CLI reference and headless docs; not yet against a real install)

- `agy -p "<prompt>"` runs one prompt and exits. `--output-format stream-json` prints NDJSON lines with an `event` field: `init` (payload `init`: `cwd`, `tools`, `permission_mode`, `model` when `--model` is passed), `step_update` (payload `step_update`: `step_index`, `state`, `step_type`, `tool_name`, `tool_info{name, parameters, output, error}`, `duration_seconds`, `usage`), and `result` (payload `result`: `status`, `response`, `error`, `duration_seconds`, `num_turns`, `usage{input_tokens, output_tokens, thinking_tokens, ...}`, `denied_actions[{action, display_name}]`).
- `--model <slug>` from `agy models`. Slugs include the effort, e.g. `gemini-4-hydrogen-high`. Which ones a Pro account lists varies, so the runs.toml entries must be checked against `agy models`.
- `--mode accept-edits|auto|plan`, `--sandbox`, `--disable-slash-commands`, `--dangerously-skip-permissions` (never used here).
- In print mode an action that needs approval is soft-denied: the run goes on, exits 0, names the action on stderr and in `denied_actions`.
- No flag to limit the tool list, to set a system prompt, to cap output tokens, to point at another settings file, or to skip rules/skills/MCP. Settings live in `~/.gemini/antigravity-cli/settings.json`; MCP in `~/.gemini/config/mcp_config.json`; skills in `~/.agents/skills`.

## Decisions

1. **Prompt as argument, save instruction appended.** The prompt goes as the `-p` value, with the same "Save the complete game as index.html in the current folder." line appended (claude gets it as an appended system prompt; `agy` has none). Stdin is left empty.
2. **Permission mode `accept-edits`.** It approves edits inside the workspace (the temp folder) and nothing else, so commands, web, MCP and outside writes are soft-denied. `auto` would approve "safe" commands, which we don't want.
3. **Strict audit instead of a reduced tool list.** Allowed tools: `view_file`, `write_to_file`, `replace_file_content`, `multi_replace_file_content`, and `list_dir` (added after the first real run, see Findings). Paths are read from every string parameter whose name contains `path`, `file` or `dir`. Any other tool, any outside path, or any entry in `denied_actions` makes the run contaminated (kept log and folder, batch stops), matching the claude rule that refused calls still count. The init tool list is not checked, since `agy` always loads its full set.
4. **Agent notes folder.** Antigravity may keep per-conversation notes under `~/.gemini`. A path under `~/.gemini` with this run's `conversation_id` as one of its folder names is treated as inside: it can only hold this run's own files.
5. **Measurements.** `api_seconds` = sum of `duration_seconds` of finished `agent_response` steps (model time, not tool time), falling back to the result's `duration_seconds`. `output_tokens` and a new `thinking_tokens` come from `result.usage`; `turns` from `num_turns`. `served_model`, `cost_usd` and `max_output_tokens` are left out.
6. **Failures.** `status` other than `SUCCESS`, or a non-zero exit, is a runner error. No `agy` message is known to mean "output limit", so every such error stops the batch, as an unknown claude error does. Timeouts work as before.
7. **Preflight warning.** Before the first `agy` run, print a warning for each of `~/.gemini/GEMINI.md`, a non-empty MCP config, or a non-empty `~/.agents/skills`.

## Risks

- Flag names and event shapes come from docs, not a real run. Task 3.1 is a smoke test on Fer's machine; the first real log settles parameter names, the notes folder and whether Gemini habitually tries commands (which would make every run contaminated; then we decide whether a refused command should count).
- Global rules or skills could still load and can't be detected from the log.

## Findings from the first real run (2026-12-14, agy on Fer's machine, gemini-4-hydrogen-high)

- `init` lists ~50 tools (browser, MCP, image, subagent...), `model` echoed, `cwd` the temp folder. Tool steps carry `tool_info.parameters` with `CommandLine` for `run_command`, as documented. `result` is nested under `result`; `denied_actions` entries are `{action, display_name}`.
- The first action was `run_command ls -la <temp folder>`. It was soft-denied, and the run ended at once: status SUCCESS, empty response, 1 turn, 81 output tokens, no file. A refused action ends the turn in print mode.
- Fix: the `agy` save line now also says the folder is empty and commands are refused, and `list_dir` inside the folder is allowed.
- Second run (after the fix): no command attempt. It wrote `index.html` with `write_file` (`Path`) and read it back twice with `read_file` (`Path`, `StartLine`, `EndLine`), all inside the folder: a clean run, rejected only because those tool names were not on the list. Both names (plus `edit_file`) are now allowed.
- After a dozen runs Fer noticed every Gemini Arkanoid was called "Prism Break". `~/.gemini/antigravity-cli/conversation_summaries.db` mentioned "prism", so runs may have seen summaries of earlier runs. Fix: every agy run gets a throwaway HOME with only the sign-in token, settings and installation id (decision 7 becomes this; the preflight now only checks the sign-in). Gemini results made before this fix should be rerun with `--force`.
