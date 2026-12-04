Build a complete maze-chase game in the style of Pac-Man.

DELIVERABLE
1. Reply with ONE self-contained HTML file: all HTML, CSS and JavaScript inline.
   No external libraries, fonts, images, audio files or network requests.
2. Do not use localStorage, sessionStorage, cookies or IndexedDB.
3. Use an original title, characters and maze. Do not copy Pac-Man's name,
   characters, art or maze layout.

PLAYFIELD AND CONTROLS
4. Draw on a <canvas> with a fixed logical size of 448x576 (a 28x36 grid of
   16-pixel tiles), scaled to fit the window while keeping its aspect ratio,
   crisp on high-DPI screens.
5. The hero moves with the arrow keys and WASD. On touch screens, a swipe sets
   the direction.
6. Turns are buffered: a direction pressed slightly before a junction is taken
   at the next junction where it is possible.
7. P or Escape pauses and shows a "Paused" overlay.

MAZE AND MOVEMENT
8. The maze is defined as data (e.g. an array of strings), not hand-placed
   code, and is left-right symmetric.
9. Movement is tile-based and smooth: the hero and the enemies never clip into
   walls and stay centered in corridors. Use frame-rate independent movement
   (delta time).
10. A wrap-around tunnel on the left and right edges. Enemies slow down inside
    it.
11. Small dots and 4 power pellets. Eating every dot clears the level.

ENEMIES
12. 4 enemies, each with a distinct color, that leave a central pen one by one
    at different times.
13. Each enemy chases differently: one targets the hero directly, one aims
    ahead of the hero, one uses another enemy's position, and one keeps its
    distance when it gets close.
14. Enemies alternate between scatter (each heads to its own corner) and chase
    on a timer, and reverse direction when the mode changes.
15. A power pellet makes the enemies frightened for a limited time: blue,
    slower and moving randomly. They flash shortly before the time ends.
16. Eating frightened enemies in a row scores 200, 400, 800 and 1600. An eaten
    enemy returns to the pen as eyes, then comes back out.
17. Enemies choose their direction only at junctions and never reverse on their
    own, except when the mode changes.

GAME FLOW
18. 3 lives. Touching a non-frightened enemy costs a life and plays a short
    death animation. At 0 show "Game Over" with the final score and a way to
    restart.
19. Each new level makes the enemies faster and the frightened time shorter,
    with a short "Level N" message.
20. A bonus item appears twice per level for a few seconds and gives extra
    points when eaten.
21. Score, high score for this session and lives are always visible. A start
    screen shows the title and the controls.

POLISH
22. Short sound effects generated with the Web Audio API (eating a dot, power
    pellet, eating an enemy, death), with M to mute. Audio must start only
    after the first user input.
23. The hero has a simple animation while moving (e.g. a mouth opening and
    closing) and faces the direction it moves in.
24. Keep the code readable, with a short comment at the top listing the
    controls.

TEST HOOK
25. Expose the live game state as window.gameState, updated every frame.
    Reading it must not change the game. Use exactly this shape:
      {
        screen: "start" | "playing" | "paused" | "dying" | "levelclear" | "gameover",
        score, highScore, lives, level, dotsLeft,   (numbers)
        hero: { col, row, dir },
        enemies: [ { col, row, mode }, ... ]         (always 4, fixed order)
      }
    col and row are maze tile coordinates (numbers). dir is "up", "down",
    "left", "right" or "none". mode is "pen", "scatter", "chase",
    "frightened" or "eaten".
