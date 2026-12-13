## MODIFIED Requirements

### Requirement: One or two cards per player
Each player SHALL play with either 1 or 2 cards in a game, as they chose. The player's page SHALL show their cards one below the other, each inside a visible rounded frame that sets it apart from the drawn balls. A single card SHALL be titled "Tu cartón", and two cards SHALL be labelled "Cartón 1" and "Cartón 2". No player SHALL have more than 2 cards.

#### Scenario: Player with two cards
- **WHEN** a player who chose 2 cartones opens their room page
- **THEN** they see two complete cards, each in its own frame, labelled "Cartón 1" and "Cartón 2"

#### Scenario: Player with one card
- **WHEN** a player who chose 1 cartón opens their room page
- **THEN** they see a single card in a frame, titled "Tu cartón"

#### Scenario: Changing the number of cards keeps the frames
- **WHEN** a player switches from 1 cartón to 2 cartones before the game starts
- **THEN** without a reload they see two framed cards labelled "Cartón 1" and "Cartón 2", and the "Tu cartón" title is gone
