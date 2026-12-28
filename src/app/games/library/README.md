# Games library

Content for the public gallery at `/games/`. Every folder here is read on each request; there is no database. A commit to `main` deploys it.

```
<game>/
  game.toml          name, prompt_version, rules_total, optional play_tests
  prompt.md          the prompt only: paste it into a model's chat as is
  <vendor>/          anthropic, openai, google, xai, deepseek, mistral, ...
    <model>/         e.g. claude-opus-5-5, gpt-5
      index.html     the model's answer, untouched
      meta.toml      optional notes
      evaluation.toml   written by evaluate_game_results
      screenshot.png    the start screen, written by evaluate_game_results
      cover.png         optional picture you made yourself; shown instead of screenshot.png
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

Instead of pasting the prompt by hand, `run_game_models` can run it against a list of models and save each result in the layout above. It runs on your own machine, with the CLI of each model's runner installed and signed in (your subscription is used, no API key needed): [Claude Code](https://code.claude.com) (`claude`) for Anthropic models, and the [Antigravity CLI](https://antigravity.google/docs/cli/reference/) (`agy`, Google AI Pro) for Gemini models.

Each game lists its own models in `<game>/runs.toml`, next to `prompt.md`, and groups them into its own batches. In `pacman`, for example, `b1` is Haiku, `b2` Sonnet, `b3` Opus 4.x, `b4` Opus 5.x, and `fable` holds the models that use usage credits on top of the plan. `[defaults]` applies to every run, and a `[[run]]` can override any of it:

```toml
[defaults]
runner = "claude"          # "claude" or "agy"
vendor = "anthropic"       # results go to <game>/<vendor>/<slug>/
max_output_tokens = 64000  # output cap per response, the same for every run
timeout_minutes = 45       # longer runs are stopped and recorded as broken

[[run]]
model = "claude-sonnet-5-5"  # passed to claude --model
slug = "claude-sonnet-5-5"   # folder name: the model id
name = "Sonnet 5.5"          # shown on the site
batch = "b1"                 # optional label for --batch
```

From `src/app`:

```
uv run --project .. python manage.py run_game_models arkanoid --list
uv run --project .. python manage.py run_game_models pacman --list --batch b1
uv run --project .. python manage.py run_game_models pacman --batch b1
uv run --project .. python manage.py run_game_models arkanoid --only claude-opus-5-5 --only claude-sonnet-5-5
uv run --project .. python manage.py run_game_models arkanoid --only claude-opus-5-5 --force
uv run --project .. python manage.py run_game_models arkanoid --batch g-high
```

- `--list` shows what would run and stops.
- Without `--batch` or `--only`, every listed model that has no result runs, including the `fable` batch. Pass `--batch` to stay within the plan.
- Each game sets its own limits in `[defaults]`: Arkanoid uses a 64000-token output cap, Pac-Man 128000. Keep a game's limits unchanged once it has results, so its numbers stay comparable.
- A model that already has a result (an `index.html` or a recorded failure) is skipped, so running the same command again finishes an interrupted batch. `--force` runs it again. A real game is only replaced if the new run succeeds, and the new `meta.toml` starts without your `outcome`, `rules_met` and `note`.
- When the model itself fails, the failure is recorded and the batch goes on. That covers hitting the output cap, hitting the time limit, or delivering no HTML. The model's folder gets a `meta.toml` with `outcome = "broken"`, `failure` (`output_limit`, `timeout` or `no_html`), `failure_detail` and the usual measurements, and no `index.html`. The gallery lists it as broken.
- Any other error stops the batch: usage limit, sign-in, unknown model, or an error the command doesn't recognise. So does a contaminated run. Only these make the command exit with an error.

What each run does:

1. Creates an empty temp folder outside the repository and starts `claude -p` there, with the prompt sent as is.
2. The agent can only Read, Write and Edit files inside that folder (`--restricted`). It has no shell, search, web or MCP tools, and your settings, `CLAUDE.md` files, memory, plugins and skills are not loaded.
3. Afterwards, every tool call in the run's log is checked. If the agent tried to touch any path outside its folder, even if it was refused, the run is reported as **contaminated**, nothing is saved, and its folder is kept for you to look at.
4. Otherwise it copies `index.html` into `<game>/<vendor>/<slug>/` and writes `meta.toml` with the run's measurements: `api_seconds`, `output_tokens`, `turns`, `cost_usd`, the requested and served model, the Claude Code version and the limits used. If the agent replied with the HTML instead of writing the file, the HTML is taken from the reply and `delivery = "reply"` is recorded.

### Gemini runs (agy)

A `[[run]]` with `runner = "agy"` and `vendor = "google"` runs `agy -p` instead (see the `g-low` and `g-high` batches in each `runs.toml`: Helium, Hydrogen, Neon and Carbon at one effort level each). Check the model ids with `agy models` first: they include the effort (`gemini-4-hydrogen-high`) and depend on the account. Use `--agy-bin` or `GAMES_AGY_BIN` if `agy` is not on your `PATH`.

`agy` can't be isolated as tightly as Claude Code, so it differs in a few ways:

- It can't turn tools off. The run uses `--mode accept-edits` and `--sandbox`: only edits inside the temp folder are approved, and everything else (commands, web, MCP, files outside) is refused without asking.
- `agy` remembers past conversations (summaries, brain notes, implicit memory under `~/.gemini/antigravity-cli/`) and loads your global rules, skills and MCP servers. So each run gets its own throwaway `HOME` holding a copy of `~/.gemini/antigravity-cli` without that memory (sign-in, settings and account state only), deleted afterwards. A run can't see earlier runs or your setup. If `agy` refreshes the token during a run, the new one is copied back to your real home.
- The audit is stricter: any tool other than reading, writing or editing a file, and any action `agy` refused, makes the run contaminated. Files `agy` keeps for the run itself under `~/.gemini` (in a folder named after the run's conversation) are allowed.
- The prompt is sent as the `-p` argument with the "save as index.html" line appended, since `agy` has no system prompt option. For `agy` that line also says the folder is empty and commands are refused: in print mode a refused command ends the agent's turn, and Gemini's first move is often an `ls`. Listing the temp folder is allowed.
- `meta.toml` gets `api_seconds` (time of the model's response steps), `output_tokens`, `thinking_tokens` (reported apart, unlike Claude where thinking is part of the output tokens) and `turns`. `agy` reports no cost or served model, and has no output cap, so `cost_usd`, `served_model` and `max_output_tokens` are left out.
- No `agy` error is known to mean "output limit", so any runner error stops the batch.

Each run's full log goes to `src/app/games/run-logs/<game>/`, which git ignores.

After a batch, run `evaluate_game_results` (below) to score the new results. Then play any game whose score looks surprising, override `outcome`, `rules_met` or `note` in its `meta.toml` if you disagree, and commit.

## Evaluate results automatically

`evaluate_game_results` scores results against the prompt's numbered rules, so you don't have to play each game to fill in `rules_met`.

### One-time setup

The browser test uses [Playwright](https://playwright.dev/python/). Playwright sits in a separate `eval` dependency group, so the production image and CI never install it. Run the command with `--group eval`, as in the examples below, and `uv` installs Playwright for you.

Its headless Chromium lives in a cache on each computer (`~/.cache/ms-playwright` on Linux and WSL, `%LOCALAPPDATA%\ms-playwright` on Windows), not in the repo. The first time it is missing, the command downloads it by itself (about 150 MB, one time per computer) and says so. To do it by hand instead (from `src/app`):

```
uv sync --project .. --group eval
uv run --project .. --group eval playwright install chromium
```

If the browser still can't start, the command stops before evaluating anything, so no judge run is paid for. To evaluate without the browser on purpose, pass `--no-browser`: only the static checks and the judge run, and the browser checks are recorded as skipped (no screenshot, no automatic outcome, no play-tests or metrics).

### Running it

From `src/app`:

```
uv run --project .. python manage.py evaluate_game_results arkanoid
uv run --project .. python manage.py evaluate_game_results pacman --only anthropic/claude-opus-5-5 --force
uv run --project .. python manage.py evaluate_game_results arkanoid --no-judge
```

- Results that already have an evaluation for the current prompt version are skipped. `--force` evaluates them again.
- `--no-judge` runs only the automatic checks. Rules they don't settle are recorded as `unknown`.
- `--judge-model` and `--judge-timeout` (in minutes) change the judge. The default is `claude-opus-5-5` with 15 minutes. Both are recorded.
- Results made with an older prompt are skipped, because they would be judged against rules they never saw.

What it does for each result:

1. **Recorded failure** (no game): all rules fail, the outcome is broken, and no judge runs.
2. **Static checks** on the HTML: browser storage, external resources, Web Audio, a canvas.
3. **Browser smoke test**, under the gallery's sandbox: does it load without errors, draw something, and react to a click, Space, Enter and the arrows? It takes four screenshots along the way.
4. **Play-tests**, through the game's test hook. `play_tests` in `game.toml` says which set runs:
   - `gamestate` (the default, Arkanoid and Pac-Man): only when the game exposes `window.gameState` (Pac-Man rule 25). It checks the start screen, movement, eating dots, enemies leaving the pen, and pause.
   - `lander` (Lunar Lander): through `window.lander` (rule 26). First, with real keys, the start screen, pause and holding thrust. Then through the hook, with no real time involved: gravity, thrust and rotation against the prompt's numbers (1% tolerance), fuel, seeded terrain, the three pads, the start of a round and the landing limits. Last, it flies the autopilot from the start of seeds 1 to 10, one tick at a time. A tick that changes the speed by more than gravity and full thrust allow, moves the ship without its speed, or adds fuel ends that flight as a crash. Rule 22 passes at 8 or more landings. The count is saved as the `autopilot` metric. Without the hook, every lander play-test except the hook check is skipped.
5. **AI judge**: one `claude -p` run with only Read access to a temp folder that holds the prompt, the game, the screenshots and `checks.json`. It isn't told which model wrote the game. It decides every rule, with evidence. Like a game run, its log is audited. It costs one judge run on your plan per result.

`<game>/checks.toml` says which check covers which rule. A failed check always fails its rule. Only checks that are conclusive both ways (no storage, no external resources, the `window.gameState` shape) can pass a rule on their own. The judge decides everything else.

The verdict goes to `<game>/<vendor>/<slug>/evaluation.toml`. It holds the rules met, the automatic outcome (broken when the game doesn't load or draw), one `[[rule]]` per rule with `pass`, `source` and `evidence`, one `[[metric]]` per score a play-test measured (`id`, `label`, `value`, `total`, such as the lander's autopilot landings), and the judge's model, cost and log. Metrics are written with `--no-judge` too. The cards and result pages show each one as a badge, for example "Autopilot 7/10 (auto)". `meta.toml` is never touched. In the gallery, your own `outcome` and `rules_met` in `meta.toml` always win. Values that only come from the evaluation are marked "(auto)". The result page lists the failed rules with their evidence.

Judge logs go to `src/app/games/run-logs/<game>/judge-<vendor>-<slug>-<time>.jsonl`.

### Screenshots for the cards

The result cards on the game and vendor pages show a picture of each game. Whenever the browser test runs, the command saves the start screen, two seconds after load and cropped to the game's canvas, as `<game>/<vendor>/<slug>/screenshot.png`, replacing the old one. Commit it with the evaluation.

To add pictures without evaluating anything (no judge, no cost), from `src/app`:

```
uv run --project .. --group eval python manage.py evaluate_game_results arkanoid --screenshots-only
uv run --project .. --group eval python manage.py evaluate_game_results pacman --screenshots-only --only anthropic/claude-opus-5-5 --force
```

It skips results that already have a `screenshot.png` (`--force` takes them again) and recorded failures, which have no game. It needs Playwright, and stops with the install commands if it is missing.

If a start screen looks dull, save your own PNG as `cover.png` in the result folder. The gallery shows `cover.png` instead of `screenshot.png`, and the commands never change it. A result with neither picture gets a placeholder.

## Change a prompt

Edit `prompt.md` and bump `prompt_version` in `game.toml` in the same commit. Results made with an older version stay listed, marked "Prompt antiguo". Older prompt texts live in git history.

## Add a game

Create `<game>/game.toml` and `<game>/prompt.md`. A game folder without both files is not listed. Add `runs.toml` to generate results with the command, and `checks.toml` to map automatic checks to the prompt's rule numbers. To use a play-test set other than `gamestate`, name it with `play_tests` in `game.toml` (`lander`, for example). An unknown name stops `evaluate_game_results` with an error.

## Sandbox

Games run in a sandbox: no cookies, no localStorage, no network, no external scripts, fonts or images. A game that needs any of those will fail here, and that is part of the result. Prompts should ask for one self-contained HTML file.
