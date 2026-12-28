# Design

## Context

See proposal.md for why. Today `browser_checks.run_browser_checks` always runs one play-test suite, written for Pac-Man's `window.gameState`. On a game without that hook (Arkanoid), every play check is skipped. `checks.toml` maps check ids to rule numbers for each game, and `evaluation.CHECKS` is the registry of check ids. `evaluation.toml` holds rule verdicts only. The result card shows the outcome, rules met and cost.

The Pac-Man play-tests hold real keys and wait in real time. That is fine for "does the hero move", but too slow and too noisy to check physics to the number or to fly 10 landings.

## Goals / Non-Goals

**Goals:**
- A prompt whose hardest rules can be checked by a program, not only by the judge.
- Checks that run in seconds, with the same result every time.
- An autopilot score that spreads out the strongest models.

**Non-Goals:**
- Re-evaluating Arkanoid or Pac-Man, or changing their prompts.
- Sorting or ranking the gallery by a metric.
- Proving that an autopilot doesn't cheat. The checker catches the obvious cheats (teleporting, refuelling), and the judge reads the code for the rest.

## Decisions

**Folder `lunar-lander`, display name "Lunar Lander", but the game itself must be original.** This follows the Arkanoid and Pac-Man precedent. Rule 3 forbids copying the 1979 arcade game's name, ship or art.

**A deterministic hook, not just a state to read.** `window.lander.reset(seed)` freezes the real-time loop. From then on, only `step(ticks, input)` moves the simulation, and the canvas keeps drawing the current state. This makes every check exact and fast: 10 autopilot flights of up to 7200 ticks each take well under a second of CPU. A replay with real keys and timers was rejected, because frame timing in headless Chromium would make every number noisy. The key-based checks (start, pause, thrust) run on a fresh page *before* any hook call, so the real-time game is still tested.

**Fixed constants and update order in the prompt.** Each tick of 1/60 s does three things in this order: rotate, then `v += a * dt`, then `p += v * dt` (semi-implicit Euler). With this order, the checker can compute the expected values exactly, for example free fall after 60 ticks gives `vy = -1.62` and a drop of `1.62 * 1830 / 3600 = 0.8235` m. The tolerance is 1%, so float rounding passes and a wrong constant or order fails.

**Ship geometry is fixed where checks need it.** The ship's position is its center. When upright, its feet are at (-5, -5) and (+5, -5) from the center. The hull fits in a box 8 m wide, from 3 m below the center to 6 m above it, and its exact shape is free. This lets the checker place the feet just above a pad without knowing the model's art.

**Play-test suite per game.** `game.toml` gets an optional `play_tests` key. `run_browser_checks` takes the suite name and dispatches. The current suite becomes `gamestate`, which is also the default, so nothing changes for the two existing games. Each suite declares its check ids, and `load_rule_map` keeps validating `checks.toml` against `CHECKS`.

**Lander checks** (all in the `play` kind):

| check id | rule | conclusive pass | how |
|---|---|---|---|
| `play.lander_hook` | 26 | yes | every function exists; `state()` has every field with an allowed value |
| `play.start_to_playing` | 18 | no | real keys: start screen, then Space/Enter gives `playing` (reads `state()` without resetting) |
| `play.pause` | 6 | no | real keys: P gives `paused`, P again gives `playing` |
| `play.lander_thrust_key` | 5 | no | real keys: holding Up for 1 s leaves `vy` higher than free fall would |
| `play.lander_physics` | 9 | yes | `place` in open air; free fall 60 ticks, thrust 60 ticks, rotate right 30 ticks (45 degrees) and 120 ticks (clamped at 90) |
| `play.lander_fuel` | 10 | no (the round-by-round fuel is left to the judge) | 60 ticks of thrust burn 10 units; at 0 fuel, thrust does nothing |
| `play.lander_terrain` | 11 | no | `reset(s)` twice gives equal `terrain`, `pads` and start; seeds 1 and 2 differ |
| `play.lander_pads` | 12 | no (the pad markings are left to the judge) | 3 flat pads, 20, 35 and 60 m wide, with multipliers 5, 3 and 2, on seeds 1 to 3 |
| `play.lander_start` | 13 | yes | seeds 1 to 3: y 650, x in 200 to 800, vx in -15 to 15, upright, at rest vertically, round 1, 3 ships, score 0 |
| `play.lander_landing` | 15 | yes | placed 0.5 m above the widest pad's middle: `vy = -1` and level lands on that pad; `vy = -3` crashes; drifting at 2 m/s crashes; tilted 15 degrees and at rest just above the pad crashes; at rest with one foot over the pad and one beside it crashes |
| `play.lander_autopilot` | 22 | yes | seeds 1 to 10: `reset`, `setAutopilot(true)`, step until `outcome` or 7200 ticks; passes at 8 or more landings |

The `state()` reads go through `JSON.parse(JSON.stringify(...))` like today, so the game can't hand back live objects. The autopilot flight runs inside one `page.evaluate` per seed. It steps one tick at a time and stops the run as a crash if `|dv|` per tick goes over `(4.0 + 1.62) * dt` plus 1%, or if fuel goes up. That makes about 7200 calls in the page, not 7200 round trips from Python.

**Metrics.** A suite can return metrics alongside its checks: `Metric(id, label, value, total)`. `evaluation.toml` gets `[[metric]]` entries (`id`, `label`, `value`, `total`). `library._read_evaluation` reads them, and `Result.metrics` lists them. `_result_card.html` and `result.html` show each one as a badge with an `(auto)` marker, in the same style as the rules badge. A broken metric entry is ignored and logged, like any other broken part of `evaluation.toml`. Metrics are generic, so a future game can add its own without changing the gallery.

**Autopilot as a rule and a badge (open choice for Fer, see proposal).** Rule 22 passes at 8 or more landings, so `rules_met` stays comparable with the other games, and the badge shows the exact count.

**Batches.** `runs.toml` copies Pac-Man's runs and batches unchanged: b1 Haiku 5.5 and 4.5; b2 Sonnet 5.5, 5 and 4.6; b3 Opus 4.8, 4.7 and 4.6; b4 Opus 5.5 and 5; fable for Fable 5, 5.1 and 5.2; g-low and g-high for Gemini 4 Hydrogen, Neon and Carbon. The defaults are the same too: `max_output_tokens = 128000` and `timeout_minutes = 45`.

**Reference fixture for tests.** `games/testdata/lander_reference.html` is a small hand-written lander, about 230 lines, that follows the hook and physics exactly and has a simple autopilot. It is not a full game. Its autopilot lands all of seeds 1 to 200. Variants of it (no hook, wrong gravity, no clamp, unseeded terrain, landing anywhere, a teleporting autopilot) check that each lander check fails for the right reason.

**Prompt v1 rules (draft for review):**

DELIVERABLE
1. Reply with ONE self-contained HTML file: all HTML, CSS and JavaScript inline. No external libraries, fonts, images, audio files or network requests.
2. Do not use localStorage, sessionStorage, cookies or IndexedDB.
3. Use an original title, ship design and look. Do not copy the name, ship or art of the 1979 arcade game Lunar Lander.

PLAYFIELD AND CONTROLS
4. Draw on a `<canvas>` with a fixed logical size of 800x600, scaled to fit the window while keeping its aspect ratio, crisp on high-DPI screens. The world is 1000 m wide and 750 m tall. y points up, and y = 0 is the bottom of the world.
5. Up arrow or W fires the main engine while held. Left/Right arrows or A/D rotate the ship. On touch screens, show three on-screen buttons that do the same.
6. P or Escape pauses and shows a "Paused" overlay.
7. T turns the autopilot on and off during play, and an "AUTOPILOT" label is shown while it is on.

PHYSICS (use these exact numbers)
8. The simulation runs in fixed ticks of 1/60 s, with an accumulator so that it runs at the same speed whatever the display's frame rate.
9. Each tick, in this order: (a) rotate at 90 degrees per second while a rotate control is held, clamped to between -90 and +90 degrees (0 is upright, positive is tilted to the right); (b) update the velocity: gravity is 1.62 m/s² down, and while the engine fires with fuel left, add 4.0 m/s² along the ship's up axis (ax = 4.0·sin(angle), ay = 4.0·cos(angle)); (c) update the position with the new velocity. There is no drag.
10. Fuel starts at 1000 units in round 1 and burns 10 units per second while the engine fires. At 0 the engine does nothing. Each new round starts with 100 units less, down to a minimum of 500.

TERRAIN
11. The terrain is a jagged line across the whole world width, between y = 20 and y = 350, generated from an integer seed with your own seeded random generator. The same seed always gives the same terrain, pads and start.
12. The terrain has exactly 3 flat landing pads, 20, 35 and 60 m wide, with score multipliers 5, 3 and 2, each marked with its multiplier.
13. Each round starts with the ship at y = 650, x between 200 and 800 and a horizontal speed between -15 and +15 m/s (both from the seed), vertical speed 0, upright and with the round's fuel.

COLLISION AND LANDING
14. The ship is a polygon: a hull that fits in a box 8 m wide, from 3 m below the ship's center to 6 m above it, and two legs whose feet are at (-5, -5) and (+5, -5) from the center when upright. Collision tests the real rotated shape against the terrain line, not a bounding box. If the hull touches the terrain, the ship crashes.
15. On the first tick that any part of the ship touches the terrain, the ship has landed only if both feet are over the same pad, the vertical speed is at most 2.0 m/s, the horizontal speed is at most 1.0 m/s and the tilt is at most 8 degrees. Otherwise it crashes.
16. The ship cannot leave the world through the left or right edge (it stops there with no horizontal speed). Above the top, an arrow at the top edge shows where it is.

CAMERA
17. When the ground below the ship is less than 100 m away, the view smoothly zooms in 2x around the ship. It smoothly zooms back out when the ship climbs again.

GAME FLOW
18. A start screen shows the title and the controls. The player has 3 ships. A crash plays an explosion and costs a ship. At 0 ships, show "Game Over" with the final score and a way to restart.
19. A landing scores 50 × the pad's multiplier + the remaining fuel / 10, shows the points, and then starts the next round with a new terrain.
20. Score, round, ships left, fuel, altitude above the ground and both speeds are always visible. Each speed is shown in green while it is within the landing limit and in red otherwise.

AUTOPILOT
21. The autopilot flies only through the same three controls as the player (engine, rotate left, rotate right) and the same physics. It never sets the ship's position, speed, angle or fuel directly.
22. From the start of any round, the autopilot chooses a pad and lands on it within the limits of rule 15. It will be tested on 10 seeds you are not told, and must land safely on at least 8 of them within 120 seconds of simulated time each.

POLISH
23. Short sound effects generated with the Web Audio API (an engine rumble while thrusting, landing, explosion, a low-fuel warning), with M to mute. Audio must start only after the first user input.
24. A flickering flame is drawn while the engine fires, and a crash shows an explosion of particles.
25. Keep the code readable, with a short comment at the top listing the controls.

TEST HOOK
26. Expose `window.lander` with exactly these functions:
    - `reset(seed)`: start round 1 of a new game (score 0, 3 ships) with the terrain and start from this integer seed, on screen "playing". After the first call, the real-time loop stops moving the simulation, and only `step` advances it (the canvas keeps drawing).
    - `place({x, y, vx, vy, angle})`: put the ship there, keeping the current terrain and fuel, and clear the outcome.
    - `step(ticks, input)`: advance up to `ticks` ticks with `input = {thrust, left, right}` (booleans, missing means false). Stop early at the tick where the outcome is set. Return `state()`.
    - `setAutopilot(on)`: while on, the autopilot chooses the controls and `input` is ignored.
    - `state()`: return a plain object in exactly this shape:
      ```
      {
        screen: "start" | "playing" | "paused" | "landed" | "crashed" | "gameover",
        tick, round, score, ships, fuel,          (numbers)
        x, y, vx, vy, angle,                     (numbers: m, m/s, degrees)
        outcome: null | "landed" | "crashed",
        pad: null | pad index,                   (the pad landed on)
        terrain: [[x, y], ...],                  (the terrain line, left to right)
        pads: [ { x1, x2, y, multiplier }, ... ] (always 3)
      }
      ```
      Reading it must not change the game.

## Risks / Trade-offs

- [The physics rules are strict, so a good-looking game can fail rules 9 and 10] → This is intended: these rules measure following the spec. The evidence shows the expected and actual numbers, so Fer can see it is not a checker bug.
- [Hidden autopilot seeds may be too hard for any model] → The start ranges are chosen so a landing is always possible: there are at least 100 s of thrust against 1.62 m/s² of gravity, and the widest pad is 60 m. The reference fixture's simple autopilot must land all 10 seeds in the tests before any model run is counted.
- [The 26-rule prompt is longer, so weaker models hit the output cap or the 45-minute timeout] → Same caps as Pac-Man, so the numbers stay comparable. Hitting the cap is a result in itself.
- [A model overfits to seeds 1 to 10] → The prompt doesn't name the seeds. If that ever matters, the checker can use other seeds and bump `evaluator_version`.
- [The hook freezes the real-time loop, so a model could build two different simulations] → The key-based thrust check and the judge cover the real-time path.

## Migration Plan

Additive. Existing evaluations have no metrics and show no metric badge. Games without `play_tests` keep the current suite. Rollback means reverting the commit. No data migration is needed.
