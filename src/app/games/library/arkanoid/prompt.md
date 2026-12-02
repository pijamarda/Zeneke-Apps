Build a complete brick-breaker game in the style of Arkanoid.

DELIVERABLE
1. Reply with ONE self-contained HTML file: all HTML, CSS and JavaScript inline.
   No external libraries, fonts, images, audio files or network requests.
2. Do not use localStorage, sessionStorage, cookies or IndexedDB.
3. Use an original look and name. Do not copy Arkanoid's art, levels or logo.

PLAYFIELD AND CONTROLS
4. Draw on a <canvas> with a fixed logical size of 480x640, scaled to fit the
   window while keeping its aspect ratio, crisp on high-DPI screens.
5. The paddle moves with Left/Right arrows and A/D, follows the mouse, and
   follows a finger on touch screens.
6. Space or click/tap launches the ball from the paddle. P or Escape pauses
   and shows a "Paused" overlay.

PHYSICS
7. The bounce angle off the paddle depends on where the ball hits it:
   center goes straight up, edges go steeply sideways. Never perfectly
   horizontal.
8. Ball speed rises slightly with each brick hit, up to a cap.
9. Use frame-rate independent movement (delta time), and no tunneling:
   a fast ball must never pass through a brick or the paddle.

BRICKS AND LEVELS
10. At least 3 levels with different layouts, defined as data
    (e.g. arrays of strings), not hand-placed code.
11. At least 3 brick types: normal (1 hit), tough (2 hits, looks cracked
    after the first), and unbreakable (does not count toward clearing).
12. Clearing all breakable bricks advances to the next level, with a short
    "Level N" message. After the last level, show a win screen.

POWER-UPS
13. Broken bricks sometimes drop a falling capsule; catching it with the
    paddle activates it. Include at least: wider paddle, multi-ball (3 balls),
    and slow ball. Each has a distinct color and letter.
14. Timed power-ups show their remaining time on screen.

GAME FLOW
15. 3 lives. Losing every ball costs a life; at 0 show "Game Over" with the
    final score and a way to restart.
16. Score and lives always visible; bricks give different points by type.
17. A start screen with the title and controls.

POLISH
18. Short sound effects generated with the Web Audio API (paddle, brick,
    power-up, life lost), with M to mute. Audio must start only after the
    first user input.
19. At least one visual juice effect: particles on brick break, screen
    shake, or a ball trail.
20. Keep the code readable, with a short comment at the top listing the
    controls.
