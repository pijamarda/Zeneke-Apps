## MODIFIED Requirements

### Requirement: Game page shows the prompt and all results
A game page SHALL show the game's current prompt as plain text with its version, and every result grouped by vendor, each linking to its result page and showing its model name and outcome. The prompt text SHALL be in a section that starts collapsed, with its title, version and copy button always visible, so the results are the first thing on the page. The visitor SHALL be able to expand and collapse it, and copy it while it is collapsed.

#### Scenario: Prompt shown verbatim
- **WHEN** a visitor opens `/games/arkanoid/`
- **THEN** the page holds the full Arkanoid prompt text exactly as stored, and its version

#### Scenario: Prompt starts collapsed
- **WHEN** a visitor opens `/games/arkanoid/`
- **THEN** the prompt title, version and copy button are visible, the prompt text is hidden, and the results follow right after the prompt header

#### Scenario: Expanding the prompt
- **WHEN** the visitor clicks the prompt header
- **THEN** the full prompt text is shown, and clicking it again hides it

#### Scenario: Copying a collapsed prompt
- **WHEN** the prompt is collapsed and the visitor clicks "Copiar prompt"
- **THEN** the full prompt text is copied to the clipboard and the prompt stays collapsed

#### Scenario: Results grouped by vendor
- **WHEN** Arkanoid has results from `anthropic/opus-5.5`, `anthropic/sonnet-5.5` and `openai/gpt-x`
- **THEN** the page shows an Anthropic group with two results and an OpenAI group with one, each group linking to its vendor page

#### Scenario: Game with no results yet
- **WHEN** a game has a prompt but no results
- **THEN** the page shows the prompt and a message that there are no results yet
