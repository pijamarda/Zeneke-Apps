# Tasks

## 1. Record model

- [x] 1.1 Add the `GameRecord` model (nullable one-to-one to `Game`, set null on delete) with the fields from design.md and a migration, and verify `makemigrations --check` reports no pending changes

## 2. Filling records during play

- [x] 2.1 Create or update the record on every draw (balls, last ball time, players, card counts, automatic interval) inside the draw transaction, and verify with tests for the first ball, unplayed games and automatic drawing
- [x] 2.2 Record línea and bingo winners, the balls at the first win and the bingo time on valid claims, count invalid claims after a refusal, and count removed players, and verify with tests for a full game, a shared prize, an invalid claim and a removed player
- [x] 2.3 Verify with tests that records survive a new game and room expiry, and that an abandoned game shows as abandoned

## 3. Admin

- [x] 3.1 Register a read-only admin (newest first, date hierarchy, finished/abandoned filter, no add/change/delete) and verify with tests that staff see the list and cannot change it, and that a non-staff visitor is redirected to the admin login
- [x] 3.2 Run the full test suite and verify it passes

## Workflow follow-up

- Archive the change after the PR is merged.
