Build a complete lunar landing game in the style of the classic arcade lander.

DELIVERABLE
1. Reply with ONE self-contained HTML file: all HTML, CSS and JavaScript inline.
   No external libraries, fonts, images, audio files or network requests.
2. Do not use localStorage, sessionStorage, cookies or IndexedDB.
3. Use an original title, ship design and look. Do not copy the name, ship or
   art of the 1979 arcade game Lunar Lander.

PLAYFIELD AND CONTROLS
4. Draw on a <canvas> with a fixed logical size of 800x600, scaled to fit the
   window while keeping its aspect ratio, crisp on high-DPI screens. The world
   is 1000 m wide and 750 m tall; y points up and y = 0 is the bottom of the
   world.
5. Up arrow or W fires the main engine while held. Left/Right arrows or A/D
   rotate the ship. On touch screens, show three on-screen buttons that do the
   same.
6. P or Escape pauses and shows a "Paused" overlay.
7. T turns the autopilot on and off during play, and an "AUTOPILOT" label is
   shown while it is on.

PHYSICS (use these exact numbers)
8. The simulation runs in fixed ticks of 1/60 s, with an accumulator, so it
   runs at the same speed whatever the display's frame rate.
9. Each tick, in this order:
   (a) rotate at 90 degrees per second while a rotate control is held, clamped
       to between -90 and +90 degrees (0 is upright, positive is tilted to the
       right, so the engine then pushes the ship to the right);
   (b) update the velocity: gravity is 1.62 m/s^2 down, and while the engine
       fires with fuel left, add 4.0 m/s^2 along the ship's up axis
       (ax = 4.0 * sin(angle), ay = 4.0 * cos(angle));
   (c) update the position with the new velocity.
   There is no drag.
10. Fuel starts at 1000 units in round 1 and burns 10 units per second while
    the engine fires. At 0 the engine does nothing. Each new round starts with
    100 units less, down to a minimum of 500.

TERRAIN
11. The terrain is a jagged line across the whole world width, between y = 20
    and y = 350, generated from an integer seed with your own seeded random
    generator. The same seed always gives the same terrain, pads and start.
12. The terrain has exactly 3 flat landing pads, 20, 35 and 60 m wide, with
    score multipliers 5, 3 and 2, each marked with its multiplier.
13. Each round starts with the ship at y = 650, x between 200 and 800 and a
    horizontal speed between -15 and +15 m/s (both from the seed), vertical
    speed 0, upright, with the round's fuel.

COLLISION AND LANDING
14. The ship is a polygon: a hull that fits in a box 8 m wide, from 3 m below
    the ship's center to 6 m above it, and two legs whose feet are at (-5, -5)
    and (+5, -5) from the center when upright. Collision tests the real
    rotated shape against the terrain line, not a bounding box. If the hull
    touches the terrain, the ship crashes.
15. On the first tick that any part of the ship touches the terrain, the ship
    has landed only if both feet are over the same pad, the vertical speed is
    at most 2.0 m/s, the horizontal speed is at most 1.0 m/s and the tilt is at
    most 8 degrees. Otherwise it crashes.
16. The ship cannot leave the world through the left or right edge (it stops
    there with no horizontal speed). Above the top, an arrow at the top edge
    shows where it is.

CAMERA
17. When the ground below the ship is less than 100 m away, the view smoothly
    zooms in 2x around the ship, and smoothly zooms back out when it climbs
    again.

GAME FLOW
18. A start screen shows the title and the controls. The player has 3 ships.
    A crash plays an explosion and costs a ship. At 0 ships show "Game Over"
    with the final score and a way to restart.
19. A landing scores 50 x the pad's multiplier + the remaining fuel / 10, shows
    the points, then starts the next round with a new terrain.
20. Score, round, ships left, fuel, altitude above the ground and both speeds
    are always visible. Each speed is shown in green while it is within the
    landing limit and in red otherwise.

AUTOPILOT
21. The autopilot flies only through the same three controls as the player
    (engine, rotate left, rotate right) and the same physics. It never sets
    the ship's position, speed, angle or fuel directly.
22. From the start of any round, the autopilot chooses a pad and lands on it
    within the limits of rule 15. It will be tested on 10 seeds you are not
    told, and must land safely on at least 8 of them, within 120 seconds of
    simulated time each.

POLISH
23. Short sound effects generated with the Web Audio API (an engine rumble
    while thrusting, landing, explosion, a low-fuel warning), with M to mute.
    Audio must start only after the first user input.
24. A flickering flame is drawn while the engine fires, and a crash shows an
    explosion of particles.
25. Keep the code readable, with a short comment at the top listing the
    controls.

TEST HOOK
26. Expose window.lander with exactly these functions:
      reset(seed)         Start round 1 of a new game (score 0, 3 ships) with
                          the terrain and start from this integer seed, on
                          screen "playing". After the first call, the
                          real-time loop stops moving the simulation and only
                          step() advances it (the canvas keeps drawing).
      place({x, y, vx, vy, angle})
                          Put the ship there, keeping the current terrain and
                          fuel, and clear the outcome.
      step(ticks, input)  Advance up to `ticks` ticks with
                          input = {thrust, left, right} (booleans; missing
                          means false). Stop early at the tick where the
                          outcome is set. Return state().
      setAutopilot(on)    While on, the autopilot chooses the controls and
                          step()'s input is ignored.
      state()             Return a plain object in exactly this shape:
      {
        screen: "start" | "playing" | "paused" | "landed" | "crashed" | "gameover",
        tick, round, score, ships, fuel,           (numbers)
        x, y, vx, vy, angle,                      (numbers: m, m/s, degrees)
        outcome: null | "landed" | "crashed",
        pad: null | index into pads,              (the pad landed on)
        terrain: [ [x, y], ... ],                 (the terrain line, left to right)
        pads: [ { x1, x2, y, multiplier }, ... ]  (always 3)
      }
    Reading state() must not change the game. Outside the test hook, the game
    plays in real time as usual.
