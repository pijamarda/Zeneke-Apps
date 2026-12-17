# Proposal

## Why

The first five Ayer editions (`2026-12-12` through `2026-12-16`) converged on the same visual formula—a twilight gouache-and-ink panoramic landscape with recurring neoclassical capitols, bays, forests, and starry skies—making consecutive days look overly similar and low in contrast. Rotating daily illustrations across three distinct, high-contrast print and comic styles breaks the visual monotony while giving each edition stronger panel separation and legibility.

## What Changes

- Replace the single open-ended editorial panorama style in the daily generation skill (`.agents/skills/ayer-daily-edition/SKILL.md`) with a deterministic 3-style rotation keyed by the event date (`edition_date.toordinal() % 3`):
  - `0` → **Risograph Screenprint** (4-color halftone dot grain on cream paper, asymmetrical rectangular Swiss editorial panels with crisp gutters, high-contrast spot inks)
  - `1` → **Ligne Claire Comic** (bright daylight flat saturated colors, crisp uniform black ink outlines, interlocking Franco-Belgian editorial comic panels)
  - `2` → **Linocut Print** (hand-carved bold black ink blockwork on stark ivory paper, dynamic diagonal panel cuts, strong black-and-white negative space accented by three vivid spot colors)
- Add explicit anti-repetition guidance to the generation skill: vary the daily spot-color accents, tailor architecture and settings to each day's actual stories rather than generic capitols/bays/starry skies, and keep all existing tasteful/non-explicit and no-text rules intact.
- Add optional `image_style` metadata support in `meta.toml`:
  - Parse `image_style` into `Edition.image_style` in `src/app/ayer/library.py`.
  - Validate in `validate_ayer` that `image_style`, when present, is a non-empty string (omitting it remains valid for backward compatibility).
  - Display `image_style` as a badge on the latest edition hero and archive edition cards, and as a `Style` row under **Generation details** on the edition page (omitted when absent).
- Keep all previously published editions (`2026-12-12` through `2026-12-16`) untouched as historical archive artifacts; the rotation starts with the next edition generated after merge.

## Capabilities

### New Capabilities

### Modified Capabilities
- `ayer`: Add optional `image_style` metadata parsing, validation, and display on the index, archive cards, and edition generation details, and update the documented daily generation skill requirement to use the deterministic 3-style rotation (`Risograph Screenprint`, `Ligne Claire Comic`, `Linocut Print`) with anti-repetition prompt rules.

## Impact

- **Agent skill**: `.agents/skills/ayer-daily-edition/SKILL.md`
- **Backend & validation**: `src/app/ayer/library.py` (`Edition`, `_load_edition`, `validate_edition_dir`)
- **Templates**: `src/app/templates/ayer/index.html`, `src/app/templates/ayer/_edition_card.html`, `src/app/templates/ayer/edition.html`
- **Tests**: `src/app/ayer/tests.py`
- **Dependencies & database**: None (file-backed app; zero new packages or migrations; no changes to existing `src/app/ayer/library/2026/12/12`–`16` editions or GitHub workflows).
