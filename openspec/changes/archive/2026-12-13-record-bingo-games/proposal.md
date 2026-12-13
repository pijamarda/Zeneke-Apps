# Proposal

## Why

Bingo keeps no history: a new game deletes the previous game's balls, cards and claims, and an idle room is deleted with everything in it after 12 hours. Fer wants to look back in a year and see how much the family played, how long games took and who won.

## What Changes

- A summary record is kept for every bingo game that drew at least one ball. It is written as the game is played and is not deleted when the host starts a new game or the room expires.
- Each record holds: room code, start time, time of the last ball and of the bingo, balls drawn, balls needed for línea and for bingo, the nicknames of the players, how many played with 1 and with 2 cartones, the línea and bingo winners, invalid claims, the automatic drawing interval used, and how many players the host removed.
- A game is shown as finished once bingo is won, and as abandoned otherwise.
- Records are visible read-only in the Django admin, with filters by date and by finished or abandoned.

## Capabilities

### New Capabilities
- `bingo-history`: lasting records of played bingo games, what they contain, and who can see them.

### Modified Capabilities

## Impact

- New model and migration in `src/app/bingo`, updates in `bingo/game.py` where balls are drawn, claims are made and players are removed, and a read-only admin.
- Nicknames are stored without an expiry date. Bingo rooms are public, so this can include nicknames of people outside the family; Fer chose to keep them.
- Sound settings are not recorded: they live only in the host's browser.
