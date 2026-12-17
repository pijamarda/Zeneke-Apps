# Tasks

## 1. Metadata parsing and validation

- [x] 1.1 Add optional `image_style: str = ''` to `Edition` and parse `meta.get('image_style')` in `_load_edition` in `src/app/ayer/library.py`; add unit tests in `src/app/ayer/tests.py` covering present and omitted `image_style` and verify from `src/app` with `uv run --project .. python manage.py test ayer.tests.AyerLibraryTests`.
- [x] 1.2 Update `validate_edition_dir` in `src/app/ayer/library.py` to reject blank or non-string `image_style` values when the key is present while keeping omitted `image_style` valid; add command tests in `src/app/ayer/tests.py` (`ValidateAyerCommandTests`) and verify from `src/app` with `uv run --project .. python manage.py test ayer.tests.ValidateAyerCommandTests` and `uv run --project .. python manage.py validate_ayer`.

## 2. Template display

- [x] 2.1 Render `image_style` as a badge on the latest edition hero (`src/app/templates/ayer/index.html`) and archive cards (`src/app/templates/ayer/_edition_card.html`), and as a `Style` row under **Generation details** on the edition page (`src/app/templates/ayer/edition.html`), omitting both when `image_style` is absent; add view tests in `src/app/ayer/tests.py` (`AyerViewTests`) covering editions with and without `image_style` across `/ayer/`, year/month archive pages, and `/ayer/<YYYY>/<MM>/<DD>/`, and verify from `src/app` with `uv run --project .. python manage.py test ayer.tests.AyerViewTests`.

## 3. Daily generation skill rotation

- [x] 3.1 Update `.agents/skills/ayer-daily-edition/SKILL.md` with the deterministic 3-style selection formula (`edition_date.toordinal() % 3` → `0: Risograph Screenprint`, `1: Ligne Claire Comic`, `2: Linocut Print`) using the fish- and bash-compatible `python3` one-liner, the three panel/medium prompt recipes, anti-repetition guardrails, and `image_style` in the `meta.toml` example; verify by running the documented `python3` command on three consecutive dates (`2026-12-16`, `2026-12-17`, `2026-12-18`) and confirming it prints all three canonical style names cleanly.

## 4. Integration verification

- [x] 4.1 Run the full Ayer test suite and library validation from `src/app` (`uv run --project .. python manage.py test ayer` and `uv run --project .. python manage.py validate_ayer`), and confirm via `git status` that existing editions (`src/app/ayer/library/2026/12/12` through `2026/12/16`) remain completely untouched.

## Workflow follow-up

- Open a pull request from `feat/rotate-ayer-styles` to `main` and merge after checks pass.
- Confirm the next automated daily edition uses the rotated style and displays its style badge and `Style` row on `https://apps.zeneke.com/ayer/`.
- Archive `rotate-ayer-illustration-styles` with `/opsx-archive` once merged.
