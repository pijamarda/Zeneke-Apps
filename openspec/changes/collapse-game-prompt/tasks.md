# Tasks

## 1. Collapsible prompt

- [ ] 1.1 In `src/app/templates/games/game.html`, wrap the prompt `<pre id="prompt-text">` in a `<details>` (closed by default) whose `<summary>` holds the "Prompt" title, version badge, a chevron and a "Ver prompt completo" hint, with the "Copiar prompt" button outside the `<summary>` in the same row; keep the copy script reading `#prompt-text`. Verify with `GalleryPageTests`: the existing verbatim/version test still passes, and a new test asserts the prompt is inside a `<details>` without the `open` attribute and that the results heading follows it.
- [ ] 1.2 Add the summary styles in `src/app/static/css/style.css` next to `.game-prompt` (no default marker, chevron rotates on `details[open]`, hint switches to "Ocultar" when open); verify by running the dev server and opening `/games/arkanoid/` at desktop and phone widths: first screen shows result screenshots, clicking the header opens and closes the prompt, and "Copiar prompt" copies the full text while collapsed without opening it.

## 2. Integration

- [ ] 2.1 Run the games test suite (`uv run --project .. python manage.py test games` from `src/app`) and verify it passes.

## Workflow follow-up

- Archive the change once it is merged and deployed (OpenSpec-only PR, so no CI run).
