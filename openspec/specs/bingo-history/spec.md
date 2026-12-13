# bingo-history Specification

## Purpose
Keeps a lasting summary of every bingo game that was played, so the site owner can look back at how often, how long and with whom the family played, after the live game data is gone.

## Requirements

### Requirement: Started games are recorded
The system SHALL create a game record when the first ball of a game is drawn. A game in which no ball is drawn SHALL NOT be recorded.

#### Scenario: First ball creates a record
- **WHEN** the host draws the first ball of a new game
- **THEN** a game record exists for that game, with the room code, the start time and 1 ball drawn

#### Scenario: Unplayed game
- **WHEN** a room is created and the host starts a new game without drawing any ball
- **THEN** no game record exists for either game

### Requirement: Records outlive the room
A game record SHALL be kept when the host starts a new game in the same room and when the room expires and is deleted.

#### Scenario: New game in the same room
- **WHEN** a game with 20 balls drawn is replaced by a new game
- **THEN** the record of the first game still exists and still shows 20 balls drawn

#### Scenario: Room expires
- **WHEN** a room whose game was played expires and is deleted
- **THEN** the record of that game still exists

### Requirement: What a game record holds
A game record SHALL hold the balls drawn, the time of the last ball, the number of balls drawn when línea and when bingo were first won, the nicknames of everyone who played, how many played with 1 and with 2 cartones, the nicknames of the línea and bingo winners, the number of invalid claims, the automatic drawing interval if one was used, and how many players the host removed.

#### Scenario: Played to the end
- **WHEN** Ana with 1 cartón and Leo with 2 cartones play, Ana wins línea at ball 18, Leo makes one invalid bingo claim, and Leo wins bingo at ball 52
- **THEN** the record lists Ana and Leo as players, 1 player with 1 cartón and 1 with 2, Ana as línea winner at 18 balls, Leo as bingo winner at 52 balls, 52 balls drawn and 1 invalid claim

#### Scenario: Shared prize
- **WHEN** Ana and Leo both win línea in the same pause
- **THEN** the record lists both as línea winners

#### Scenario: Removed player is still listed
- **WHEN** Eva plays some balls and is then removed by the host
- **THEN** the record still lists Eva among the players and counts 1 removed player

#### Scenario: Automatic drawing
- **WHEN** balls are drawn with automatic drawing every 10 seconds
- **THEN** the record shows an automatic interval of 10 seconds

### Requirement: Finished and abandoned games
A game record SHALL show the game as finished, with the time bingo was won, once a valid bingo claim is made. A recorded game with no bingo SHALL show as abandoned.

#### Scenario: Finished game
- **WHEN** a player wins bingo
- **THEN** the record shows the game as finished with the time of the bingo

#### Scenario: Abandoned game
- **WHEN** the host starts a new game after 30 balls without a bingo
- **THEN** the record of the first game shows it as abandoned, with the time of its last ball

### Requirement: Only staff can see game records
Game records SHALL be visible only in the admin site, to staff, read-only, and SHALL be listed newest first and filterable by date and by finished or abandoned.

#### Scenario: Staff views records
- **WHEN** a staff user opens the game records in the admin
- **THEN** they see the records newest first and cannot add, change or delete them

#### Scenario: Not shown to players
- **WHEN** a visitor who is not staff tries to open the game records
- **THEN** they are sent to the admin login page
