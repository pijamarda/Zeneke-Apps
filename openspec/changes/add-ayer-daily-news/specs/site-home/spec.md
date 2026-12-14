# Spec Delta

## MODIFIED Requirements

### Requirement: App cards on the home page
The home page SHALL show a card for each app the visitor can open: Bingo, Fercoins, Juegos and Ayer for everyone. Each card SHALL link to that app.

#### Scenario: Signed-out visitor
- **WHEN** an anonymous visitor opens the home page
- **THEN** it shows a Bingo card linking to the Bingo start page, a Fercoins card linking to the Fercoins dashboard, a Juegos card linking to `/games/` and an Ayer card linking to `/ayer/`

#### Scenario: Signed-in kid
- **WHEN** a signed-in kid opens the home page
- **THEN** it shows the Bingo, Fercoins, Juegos and Ayer cards

#### Scenario: Juegos card needs no sign-in
- **WHEN** an anonymous visitor opens the home page
- **THEN** the Juegos card has no sign-in note

#### Scenario: Ayer card needs no sign-in
- **WHEN** an anonymous visitor opens the home page
- **THEN** the Ayer card has no sign-in note
