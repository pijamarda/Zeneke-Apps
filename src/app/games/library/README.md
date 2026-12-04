# Games library

Content for the public gallery at `/games/`. Every folder here is read on each request; there is no database. A commit to `main` deploys it.

```
<game>/
  game.toml          name, prompt_version, rules_total
  prompt.md          the prompt only: paste it into a model's chat as is
  <vendor>/          anthropic, openai, google, xai, deepseek, mistral, ...
    <model>/         e.g. claude-opus-5-5, gpt-5
      index.html     the model's answer, untouched
      meta.toml      optional notes
```

Folder names may only use lowercase letters, digits, dots and hyphens, and must not start with a dot. Anything else is ignored. By convention a model folder is the model's full id, with hyphens and no dots: `claude-haiku-5-5`, not `haiku-5.5`.

## Add a result

1. Open a new chat with the model, paste `prompt.md` exactly, send it once.
2. Create the folder and save the HTML the model gave you as `index.html` (from `src/app`):

   ```
   mkdir -p games/library/arkanoid/anthropic/claude-opus-5-5
   ```

3. Add `games/library/arkanoid/anthropic/claude-opus-5-5/meta.toml`:

   ```toml
   name = "Opus 5.5"            # shown on the pages; defaults to the folder name
   date = 2026-12-03            # the day you ran it (TOML date, no quotes)
   prompt_version = 1           # the prompt_version in game.toml when you ran it
   outcome = "first-try"        # first-try | with-fixes | broken
   rules_met = 18               # how many numbered rules it got right
   note = "Paddle feels great; no sound."
   ```

   Every field is optional. Any other `outcome` shows as "Desconocido". A broken `meta.toml` is ignored (and logged), never an error page.

4. Check it locally (from `src/app`), then open http://localhost:8000/games/arkanoid/:

   ```
   uv run --project .. python manage.py runserver
   ```

5. Commit and push. If you had to fix the game by hand, commit the fixed file and use `outcome = "with-fixes"`.

## Generate results with the command

Instead of pasting the prompt by hand, `run_game_models` can run it against a list of models and save each result in the layout above. It runs on your own machine, with [Claude Code](https://code.claude.com) installed and signed in (your subscription is used, no API key needed).

List the models in `<game>/runs.toml`, next to `prompt.md`. `[defaults]` applies to every run, and a `[[run]]` can override any of it:

```toml
[defaults]
runner = "claude"          # only "claude" for now
vendor = "anthropic"       # results go to <game>/<vendor>/<slug>/
max_output_tokens = 64000  # same output cap for every run
timeout_minutes = 45       # longer runs are stopped and fail

[[run]]
model = "claude-sonnet-5-5"  # passed to claude --model
slug = "claude-sonnet-5-5"   # folder name: the model id
name = "Sonnet 5.5"          # shown on the site
batch = "b1"                 # optional label for --batch
```

From `src/app`:

```
uv run --project .. python manage.py run_game_models arkanoid --list
uv run --project .. python manage.py run_game_models arkanoid --batch b1
uv run --project .. python manage.py run_game_models arkanoid --only claude-opus-5-5 --only claude-sonnet-5-5
uv run --project .. python manage.py run_game_models arkanoid --only claude-opus-5-5 --force
```

- `--list` shows what would run and stops.
- A model that already has an `index.html` is skipped, so running the same command again finishes an interrupted batch. `--force` runs it again. The old result is only replaced if the new run succeeds, and the new `meta.toml` starts without your `outcome`, `rules_met` and `note`.
- The batch stops at the first runner error (usage limit, sign-in, unknown model) or timeout.

What each run does:

1. Creates an empty temp folder outside the repository and starts `claude -p` there, with the prompt sent as is.
2. The agent can only Read, Write and Edit files inside that folder (`--restricted`). It has no shell, search, web or MCP tools, and your settings, `CLAUDE.md` files, memory, plugins and skills are not loaded.
3. Afterwards, every tool call in the run's log is checked. If the agent tried to touch any path outside its folder, even if it was refused, the run is reported as **contaminated**, nothing is saved, and its folder is kept for you to look at.
4. Otherwise it copies `index.html` into `<game>/<vendor>/<slug>/` and writes `meta.toml` with the run's measurements: `api_seconds`, `output_tokens`, `turns`, `cost_usd`, the requested and served model, the Claude Code version and the limits used. If the agent replied with the HTML instead of writing the file, the HTML is taken from the reply and `delivery = "reply"` is recorded.

Each run's full log goes to `src/app/games/run-logs/<game>/`, which git ignores.

After a batch, play each new game, add `outcome`, `rules_met` and `note` to its `meta.toml`, and commit.

## Change a prompt

Edit `prompt.md` and bump `prompt_version` in `game.toml` in the same commit. Results made with an older version stay listed, marked "Prompt antiguo". Older prompt texts live in git history.

## Add a game

Create `<game>/game.toml` and `<game>/prompt.md`. A game folder without both files is not listed.

## Sandbox

Games run in a sandbox: no cookies, no localStorage, no network, no external scripts, fonts or images. A game that needs any of those will fail here, and that is part of the result. Prompts should ask for one self-contained HTML file.
