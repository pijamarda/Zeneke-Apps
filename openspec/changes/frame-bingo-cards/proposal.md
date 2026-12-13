# Proposal

## Why

Fer's grandfather, playing as a player on his phone, could not tell where his own numbers were: the card cells and the strip of drawn balls are both white shapes with bold dark numbers, the card has no frame, and a single card has no title. He confused the history of drawn balls with his card.

## What Changes

- Each card on the player's page is drawn inside a rounded frame, so it reads as one object clearly separate from the drawn-balls strip.
- A player with one card sees it titled "Tu cartón" (previously it had no label). Players with two cards keep "Cartón 1" and "Cartón 2".

## Capabilities

### New Capabilities

### Modified Capabilities
- `bingo-game`: "One or two cards per player" now requires every card to be framed and a single card to be titled "Tu cartón".

## Impact

- `src/app/templates/bingo/player.html`, `src/app/static/bingo/bingo.js` (cards rebuilt in the browser when the card count changes), `src/app/static/bingo/bingo.css`.
- Bingo tests in `src/app/bingo/tests.py`. No model, URL or API changes.
