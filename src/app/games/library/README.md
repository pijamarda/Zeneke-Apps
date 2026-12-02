# Games library

Content for the public gallery at `/games/`. Every folder here is read on each request; there is no database. A commit to `main` deploys it.

```
<game>/
  game.toml          name, prompt_version, rules_total
  prompt.md          the prompt only: paste it into a model's chat as is
  <vendor>/          anthropic, openai, google, xai, deepseek, mistral, ...
    <model>/         e.g. opus-5.5, sonnet-5.5, gpt-5
      index.html     the model's answer, untouched
      meta.toml      optional notes
```

Folder names may only use lowercase letters, digits, dots and hyphens, and must not start with a dot. Anything else is ignored.

## Add a result

1. Open a new chat with the model, paste `prompt.md` exactly, send it once.
2. Create the folder and save the HTML the model gave you as `index.html` (from `src/app`):

   ```
   mkdir -p games/library/arkanoid/anthropic/opus-5.5
   ```

3. Add `games/library/arkanoid/anthropic/opus-5.5/meta.toml`:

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

## Change a prompt

Edit `prompt.md` and bump `prompt_version` in `game.toml` in the same commit. Results made with an older version stay listed, marked "Prompt antiguo". Older prompt texts live in git history.

## Add a game

Create `<game>/game.toml` and `<game>/prompt.md`. A game folder without both files is not listed.

## Sandbox

Games run in a sandbox: no cookies, no localStorage, no network, no external scripts, fonts or images. A game that needs any of those will fail here, and that is part of the result. Prompts should ask for one self-contained HTML file.
