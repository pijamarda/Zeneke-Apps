# Design

## Context

`games/game.html` renders the prompt as a `<pre class="game-prompt">` (max 24rem, scrolls) under a header row with the title, a version badge and a "Copiar prompt" button whose script copies `#prompt-text` `textContent`. Results follow, and each card already has a 3:4 screenshot (`.game-picture`). The page uses Bootstrap 5 with bootstrap-icons from `base.html`.

## Goals / Non-Goals

**Goals:** prompt collapsed by default; no extra click needed to copy it; works without JavaScript for expand/collapse.

**Non-Goals:** remembering open/closed state between visits; changing card or screenshot size; moving the prompt below the results; any change to vendor or result pages.

## Decisions

- **Native `<details>`/`<summary>` instead of Bootstrap's collapse plugin.** It needs no JS, is keyboard and screen-reader accessible, and the text stays in the HTML (so the verbatim test and Ctrl+F keep working). Alternative considered: Bootstrap `collapse` with a toggle button; it adds JS dependence for the same result.
- **The summary is the title row ("Prompt" + version + a chevron that turns when open).** The copy button sits outside `<summary>`, in the same visual row, so clicking it never toggles the section. Placing a button inside `<summary>` would toggle on click and is invalid interactive nesting.
- **Copy keeps reading `textContent` of the hidden `<pre>`.** `textContent` ignores visibility, so copying a collapsed prompt needs no change beyond keeping the id.
- **Collapsed summary shows a one-line hint ("Ver prompt completo" / "Ocultar")** so visitors know it opens; the open state keeps the existing 24rem scroll box.

## Risks / Trade-offs

- [Visitors may not notice the prompt exists] → the header with the version badge and copy button stays visible, plus the hint text and chevron.
- [Layout of a button next to `<summary>`] → use a flex row wrapper; check on a narrow (phone) viewport that the button does not overlap the title.
