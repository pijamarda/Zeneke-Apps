# Design

## Context

See proposal.md for the motivation and specs/ for the required behavior.

Relevant facts about the codebase today:

- Each app is a Django app mounted in `src/app/backend/urls.py` (`bingo/`, `fercoins/`, `''` for `core`). Templates live in `src/app/templates/<app>/` and extend `templates/base.html` (Spanish UI, Bootstrap 5 from a CDN, dark theme).
- `XFrameOptionsMiddleware` is on with the default `DENY`. There is no site-wide Content-Security-Policy, neither in Django settings nor in the Caddy config documented in DEPLOY.md (a plain `reverse_proxy`).
- Static files go through WhiteNoise from `static/` and `staticfiles/`. The Docker image copies all of `src/`, so any other folder under `src/app/` ships with the app.
- Python is 3.12, so `tomllib` is in the standard library. There is no YAML or Markdown dependency.

## Goals / Non-Goals

**Goals:**
- Adding a result is: create a folder, paste the HTML, write a few lines of notes, commit.
- A generated game can never act as the visitor on apps.zeneke.com, even if it is hostile.
- No models, migrations or new dependencies.

**Non-Goals:**
- Caching or indexing the content folder. It holds a handful of small files; reading it per request is fine.
- Keeping old prompt versions as separate files. `prompt.md` is always the current prompt; older versions live in git history, and each result records which version it used.
- Validating that a model's output actually follows the rules. Fer scores `rules_met` by hand.

## Decisions

### 1. A new `games` Django app with a content folder inside it

The app lives at `src/app/games/` and its content at `src/app/games/library/`. The location is a setting, `GAMES_LIBRARY_DIR`, defaulting to that folder, so tests can point it at a temporary folder with `override_settings`.

Layout:

```
games/library/
  arkanoid/
    game.toml          name = "Arkanoid", prompt_version = 1, rules_total = 20
    prompt.md          the prompt text only, copied to models verbatim
    anthropic/
      opus-5.5/
        index.html     the model's output, untouched
        meta.toml      optional notes
```

`prompt.md` holds nothing but the prompt, so it can be pasted into a chat as is. Game-level facts (display name, prompt version, number of rules) go in `game.toml` next to it. A game folder needs both files to be listed.

`meta.toml` fields, all optional:

```toml
name = "Opus 5.5"            # default: the folder name
date = 2026-12-03            # TOML date
prompt_version = 1
outcome = "first-try"        # first-try | with-fixes | broken
rules_met = 18
note = "Paddle feels great; no sound."
```

Alternatives considered: YAML (needs a new dependency), JSON (no comments, awkward to hand-edit), front matter inside `prompt.md` (would get pasted into the model's chat). A database with an admin page was rejected in exploration: results are produced by hand and belong in git with the prompt.

Content is deliberately **not** under `static/`. WhiteNoise would then serve the HTML without the sandbox headers, at a guessable URL.

### 2. Reading the folder: a small loader module

`games/library.py` turns the folder into plain dataclasses (`Game`, `Result`) on each request. It:

- lists games as subfolders with `game.toml` and `prompt.md`;
- lists results as `<vendor>/<model>/` folders that contain `index.html`;
- parses TOML with `tomllib`; a `meta.toml` that fails to parse is treated as absent, and the error is logged, so one bad file never breaks a page;
- maps vendor slugs to display names with a small dict (`anthropic` -> Anthropic, `openai` -> OpenAI, `google` -> Google, `xai` -> xAI, `deepseek` -> DeepSeek, `mistral` -> Mistral), falling back to the slug title-cased;
- sorts vendors by display name and results by model name.

Hidden entries (starting with a dot) and anything that is not a slug are skipped.

### 3. URLs and path safety

```
/games/                                   games:index
/games/<game>/                            games:game
/games/<game>/<vendor>/                   games:vendor
/games/<game>/<vendor>/<model>/           games:result
/games/<game>/<vendor>/<model>/play/      games:play   (raw HTML)
```

A custom path converter matches `[a-z0-9][a-z0-9.-]*`, so `..`, dot-files, slashes and upper case never reach a view. As a second guard the loader resolves every path and checks it is inside the library folder (`Path.is_relative_to`) before touching it. Anything missing raises `Http404`.

`play` is a fixed word and cannot clash with a model slug, because it is one level deeper than any model folder.

### 4. Sandbox: header on the raw file, attribute on the frame

The `play` view returns `index.html` with:

```
Content-Security-Policy: sandbox allow-scripts allow-pointer-lock;
  default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline';
  img-src data: blob:; media-src data: blob:; font-src data:;
  connect-src 'none'; frame-ancestors 'self'
X-Frame-Options: SAMEORIGIN
Cache-Control: public, max-age=300
```

- `sandbox` without `allow-same-origin` gives the document an opaque origin: no cookies, no storage, and requests to the site carry no session. This applies even when the URL is opened in its own tab, which the iframe attribute alone would not cover.
- `connect-src 'none'` and `default-src 'none'` stop network access and external scripts, so a game that ignored rule 1 visibly fails, which is the honest result.
- `allow-pointer-lock` is harmless and lets a paddle game capture the mouse. Forms, popups, top navigation and modals stay blocked.
- The view uses `@xframe_options_sameorigin` so only this view relaxes the site's `DENY`. `frame-ancestors 'self'` is the CSP equivalent for modern browsers.

The result page frames it with `<iframe sandbox="allow-scripts allow-pointer-lock" src="...play/">`, so the frame is sandboxed even if a header were lost on the way.

Alternative considered: a separate origin (e.g. `games.zeneke.com`) for the raw files. It is the strongest isolation, but needs DNS, a Caddy site and a second host in `ALLOWED_HOSTS`. The opaque origin from the sandbox gives the same cookie and session isolation for this use, so a separate host is left as a later hardening step.

### 5. Pages and templates

Templates in `templates/games/`, Spanish like the rest of the site, extending `base.html`:

- `index.html`: one card per game with its result count.
- `game.html`: the prompt in a `<pre>` with a "Copiar prompt" button (a few lines of page JS on our page, not in the game), prompt version badge, then a section per vendor with result cards (model name, outcome badge, rules met as `18/20`, "prompt antiguo" badge when the version differs).
- `vendor.html`: the same result cards for one vendor.
- `result.html`: breadcrumbs, the sandboxed iframe in a 3:4 box that fits the viewport, a "Pantalla completa" link to the raw file, and the notes.

Outcome labels: `first-try` -> "A la primera", `with-fixes` -> "Con arreglos", `broken` -> "Roto", anything else -> "Desconocido".

The home page gets a Juegos card (🕹️, "Cómo programan juegos distintas IAs con el mismo prompt.") and the navbar a Juegos link.

### 6. Arkanoid prompt v1

`library/arkanoid/prompt.md` holds the 20-rule prompt agreed with Fer in exploration, word for word (see the appendix below), and `game.toml` sets `prompt_version = 1`, `rules_total = 20`. No results ship with this change.

### 7. Tests

`games/tests.py` builds a temporary library per test class (`tempfile.TemporaryDirectory` + `override_settings(GAMES_LIBRARY_DIR=...)`) with a couple of fake results, and covers each spec scenario: listing, grouping, filters, 404s and traversal, notes fallback, outcome mapping, old-prompt badge, headers on `play`, iframe attributes, `X-Frame-Options` on normal pages, anonymous access. One test reads the real library and checks Arkanoid's prompt has rules 1 to 20 and matches `rules_total`. `core/tests.py` `HomePageTests` gains the Juegos card.

## Risks / Trade-offs

- [A browser that ignores the CSP `sandbox` directive when the file is opened directly] -> Every current browser supports it; the iframe attribute still protects the normal path. A separate origin (decision 4) is the fallback if this ever matters.
- [`frame-ancestors 'self'` inside a sandboxed document might be checked against the opaque origin and block the frame] -> The spec defines `'self'` against the resource's URL origin, not its sandboxed origin; a task checks it in a real browser (Playwright) before merging. If it fails, drop `frame-ancestors` and rely on `X-Frame-Options: SAMEORIGIN`.
- [A large or CPU-hungry generated game slows the visitor's tab] -> Accepted; it only affects the visitor who chose to open it. The game page lists results without loading them.
- [A malformed `meta.toml` committed by hand] -> Treated as missing and logged, never a 500.
- [Prompt edits make old results incomparable] -> `prompt_version` is bumped by hand with any change to `prompt.md`, and old results are flagged.

## Migration Plan

Pure addition: no migrations, no settings that need values in production. Deploys through the normal CI path. Rollback is reverting the merge commit.

## Appendix: Arkanoid prompt v1

The exact content of `games/library/arkanoid/prompt.md`:

```
Build a complete brick-breaker game in the style of Arkanoid.

DELIVERABLE
1. Reply with ONE self-contained HTML file: all HTML, CSS and JavaScript inline.
   No external libraries, fonts, images, audio files or network requests.
2. Do not use localStorage, sessionStorage, cookies or IndexedDB.
3. Use an original look and name. Do not copy Arkanoid's art, levels or logo.

PLAYFIELD AND CONTROLS
4. Draw on a <canvas> with a fixed logical size of 480x640, scaled to fit the
   window while keeping its aspect ratio, crisp on high-DPI screens.
5. The paddle moves with Left/Right arrows and A/D, follows the mouse, and
   follows a finger on touch screens.
6. Space or click/tap launches the ball from the paddle. P or Escape pauses
   and shows a "Paused" overlay.

PHYSICS
7. The bounce angle off the paddle depends on where the ball hits it:
   center goes straight up, edges go steeply sideways. Never perfectly
   horizontal.
8. Ball speed rises slightly with each brick hit, up to a cap.
9. Use frame-rate independent movement (delta time), and no tunneling:
   a fast ball must never pass through a brick or the paddle.

BRICKS AND LEVELS
10. At least 3 levels with different layouts, defined as data
    (e.g. arrays of strings), not hand-placed code.
11. At least 3 brick types: normal (1 hit), tough (2 hits, looks cracked
    after the first), and unbreakable (does not count toward clearing).
12. Clearing all breakable bricks advances to the next level, with a short
    "Level N" message. After the last level, show a win screen.

POWER-UPS
13. Broken bricks sometimes drop a falling capsule; catching it with the
    paddle activates it. Include at least: wider paddle, multi-ball (3 balls),
    and slow ball. Each has a distinct color and letter.
14. Timed power-ups show their remaining time on screen.

GAME FLOW
15. 3 lives. Losing every ball costs a life; at 0 show "Game Over" with the
    final score and a way to restart.
16. Score and lives always visible; bricks give different points by type.
17. A start screen with the title and controls.

POLISH
18. Short sound effects generated with the Web Audio API (paddle, brick,
    power-up, life lost), with M to mute. Audio must start only after the
    first user input.
19. At least one visual juice effect: particles on brick break, screen
    shake, or a ball trail.
20. Keep the code readable, with a short comment at the top listing the
    controls.
```
