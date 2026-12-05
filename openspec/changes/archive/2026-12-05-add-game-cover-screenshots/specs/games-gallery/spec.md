# Spec Delta

## ADDED Requirements

### Requirement: A result's picture comes from its folder
A result's picture SHALL be its folder's `cover.png` when present, otherwise its `screenshot.png`, otherwise none. A file that is not a regular file inside the content folder SHALL count as absent.

#### Scenario: Hand-made cover wins
- **WHEN** a result folder holds both `cover.png` and `screenshot.png`
- **THEN** the gallery uses `cover.png`

#### Scenario: Only the automatic screenshot
- **WHEN** a result folder holds only `screenshot.png`
- **THEN** the gallery uses `screenshot.png`

#### Scenario: Picture pointing outside the library
- **WHEN** `cover.png` is a symlink to a file outside the content folder
- **THEN** it is ignored, and `screenshot.png` is used if present

### Requirement: The picture has its own public URL
`/games/<game>/<vendor>/<model>/picture/` SHALL return the result's picture as `image/png` to any visitor, signed in or not, with a cache lifetime. A result with no picture, and an unknown result, SHALL return 404.

#### Scenario: Anonymous visitor loads a picture
- **WHEN** a signed-out visitor requests the picture URL of a result that has a screenshot
- **THEN** the response is 200 with content type `image/png` and a `Cache-Control` header

#### Scenario: Result without a picture
- **WHEN** the picture URL of a result with no `cover.png` or `screenshot.png` is requested
- **THEN** the response is 404

### Requirement: Result cards show the picture
Each result card on the game and vendor pages SHALL show the result's picture above its name and badges, in a frame with a fixed portrait ratio, scaled to fit without cropping, and loaded lazily. A result with no picture SHALL show a placeholder of the same size, so the cards in a row line up.

#### Scenario: Card with a screenshot
- **WHEN** a visitor opens `/games/arkanoid/` and a result has a `screenshot.png`
- **THEN** its card shows that picture from the result's picture URL, with the model name as its alt text

#### Scenario: Broken result
- **WHEN** a result records a failed run and has no picture
- **THEN** its card shows the placeholder in place of the picture, and the rest of the card is unchanged
