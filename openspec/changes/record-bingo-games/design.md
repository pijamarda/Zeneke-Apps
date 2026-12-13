# Design

## Context

Live game data (`Game`, `Card`, `Claim`) is deleted by `game.new_game` and by room expiry (`Room.objects.expired().delete()` cascades). A game is never explicitly "ended": a bingo pause runs out and the stage settles to finished on the next read, without a write. So there is no single moment to write a summary at the end.

## Goals / Non-Goals

**Goals:** keep one row per started game that survives deletion of the live data; fill it incrementally in the same transactions that change the game; view it in the admin.

**Non-Goals:** charts or a stats page; recording sound settings; recording individual balls or marks; editing or deleting records from the admin.

## Decisions

- **`GameRecord` model, filled as the game is played.** It is created on the first ball and linked to its `Game` with a nullable one-to-one that is set to null when the game is deleted. Every write happens inside the transaction that already changes the game, so a retried or refused action never leaves a half-updated record. The alternative, one summary written when the game ends, would need hooks in new-game, expiry and the lazy pause end, and an expired room's game would be lost if a hook were missed.
- **Games with no ball are not recorded.** A room that is created and left, or a new game that is never started, says nothing about play.
- **Players.** On every draw the record's nickname list becomes the union of what it had and the players who currently have cards, so a player who leaves or is removed is still listed. The 1-card and 2-card counts are those of the players present at the latest draw.
- **Finished vs abandoned.** `ended_at` is set at the first valid bingo claim. With no bingo, the game is abandoned, and `last_ball_at` marks its end for duration.
- **Invalid claims** are counted after the claim transaction is refused, with an `F()` update, because the refusal rolls back anything written inside it.
- **Automatic drawing.** At each draw, if the room has an automatic interval, it is stored on the record (the latest interval used).
- **Admin** is read-only: no add, change or delete permission, with `date_hierarchy` on start time and a filter on finished or abandoned.

## Risks / Trade-offs

- [Records grow forever] -> One small row per game; a family plays a few games a week.
- [Nicknames of strangers kept indefinitely] -> Fer chose this; records are visible to admin staff only.
- [Card counts can miss a player removed before the last draw] -> Their nickname is still listed; the counts are documented as "at the last ball".

## Migration Plan

One additive migration with a new table. Games played before the deploy have no record. Rollback: revert the code and the migration; nothing else depends on the table.
