# Design

## Context

`evaluate_game_results` already loads each game in headless Chromium under the gallery's CSP, in a 900x1000 viewport, and takes `01-start.png` two seconds after load (`browser_checks._smoke`). The shots live in a `tempfile.TemporaryDirectory` that is deleted once the judge has read them. Result folders are plain files in `games/library/`, read on each request by `games/library.py`; the server never runs Playwright. Cards are one shared template, `templates/games/_result_card.html`, used by the game and vendor pages.

## Goals / Non-Goals

**Goals:**
- Reuse the shot the evaluator already takes, so capture costs nothing extra.
- Pictures are committed files, so the server only serves them.
- Fer can replace any picture by hand without the tooling overwriting it.

**Non-Goals:**
- Showing the picture on the result page itself (it already shows the live game), or as an Open Graph image. Easy follow-ups.
- Pictures of gameplay, animated previews or live iframe thumbnails.
- Resizing or converting images on the server.

## Decisions

**Two file names: `screenshot.png` (automatic) and `cover.png` (by hand).** The tool owns one and never touches the other, and the gallery prefers `cover.png`. Alternative: one `cover.png` plus a flag in `meta.toml` or `evaluation.toml` saying who made it. Rejected because a stale flag or a hand-copied file would let the tool overwrite Fer's picture; with two names, that cannot happen.

**Crop to the canvas element.** The viewport is 900x1000 and most games draw a 480x640-ish canvas in the middle. `locator.screenshot()` on the largest visible `<canvas>` captures its box as drawn, including any HTML title overlaid on it. Without a canvas, use the full viewport shot. Taken at the same moment as `01-start` (a second screenshot of the same frame, not a re-run), so the smoke checks keep comparing the same images they do today.

**PNG, no conversion.** Playwright writes PNG directly. A canvas shot is about 50 to 200 KB, so about 2 MB for the current library. WebP or JPEG would need Pillow (a new dependency) or lose crisp pixel edges. Revisit if the folder grows past a few dozen MB.

**Save whenever the start screen was captured.** The evaluator copies the crop into the result folder right after the browser step, before the judge, so a failed judge still leaves a fresh picture. If the browser checks are skipped (no Playwright), nothing is written and an older screenshot stays.

**`--screenshots-only` on the existing command.** It reuses game loading, `--only`, `--force` and the sandboxed page, and runs `run_browser_checks` with only the capture used. It skips results whose `screenshot.png` exists unless `--force`, and ignores whether a result is evaluated or made with an older prompt. Unlike the full evaluation, missing Playwright is an error here, since producing pictures is the only point. Alternative: a separate `capture_game_screenshots` command. Rejected: same inputs, same flags, more code.

**Served by a view at `<model>/picture/`.** `library.Result` gets a `picture_file` (path or None) using the same `_inside` containment check as `index.html`. The view returns a `FileResponse` with `image/png` and `Cache-Control: public, max-age=3600`. The card uses `?v=<mtime>` on the URL so a refreshed picture is not stuck in caches. Alternative: copy pictures into static files at build time. Rejected: the library is read live and the Docker build should not need to know about results.

**Card layout.** A `div` with `aspect-ratio: 3 / 4` and a dark background holds an `img` with `object-fit: contain`, `loading="lazy"` and `alt="<model name>"`. Portrait fits Arkanoid (480x640) and Pac-Man start screens without cropping the title; landscape shots get bars. No picture: the same box with a muted `bi-controller` icon. Styles go in the existing site stylesheet next to `.app-card`.

## Risks / Trade-offs

- [A title screen that fades in may still be blank at 2 s] -> Fer can drop in a `cover.png`; the delay stays the same so smoke checks don't change.
- [Repo grows with every result and every re-capture] -> Small PNGs; `--screenshots-only` skips existing pictures by default.
- [A canvas sized with CSS to fill the window would be captured at viewport size] -> Still a good picture; `object-fit: contain` handles any ratio.
- [Picture of a game showing something unexpected] -> Same exposure as the playable game itself, which is already public; the PNG is rendered by us, not served from model-written HTML.

## Migration Plan

Ship the code, then on Fer's machine run `evaluate_game_results arkanoid --screenshots-only` and the same for `pacman`, commit the PNGs, push. Until then every card shows the placeholder, so the deploy order doesn't matter. Rollback is reverting the code; leftover PNGs are harmless.
