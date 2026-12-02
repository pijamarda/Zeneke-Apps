# Spec Delta

## MODIFIED Requirements

### Requirement: App cards on the home page
The home page SHALL show a card for each app the visitor can open: Bingo, Fercoins and Juegos for everyone. Each card SHALL link to that app.

#### Scenario: Signed-out visitor
- **WHEN** an anonymous visitor opens the home page
- **THEN** it shows a Bingo card linking to the Bingo start page, a Fercoins card linking to the Fercoins dashboard and a Juegos card linking to `/games/`

#### Scenario: Signed-in kid
- **WHEN** a signed-in kid opens the home page
- **THEN** it shows the Bingo, Fercoins and Juegos cards

#### Scenario: Juegos card needs no sign-in
- **WHEN** an anonymous visitor opens the home page
- **THEN** the Juegos card has no sign-in note
