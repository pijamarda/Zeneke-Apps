"""The "lander" play-tests: drive a Lunar Lander result through window.lander.

Two pages, both under the gallery sandbox (browser_checks._GamePage):

1. Real time, before any hook call that would freeze the game: the start
   screen, pause, and holding the thrust key. Only state() is read.
2. Through the hook, with no real time involved: reset(seed), place(...),
   step(ticks, input). The physics, fuel, terrain, pads, start, landing
   limits and the autopilot are compared with the numbers of prompt v1.

Every expected number below comes from the prompt (rules 9 to 15 and 22), so
a change to those rules needs a change here and a new evaluator_version.
"""
import math
import time

from .evaluation import FAIL, PASS, SKIP, CheckResult, Metric

LANDER_CHECKS = (
    'play.lander_hook', 'play.start_to_playing', 'play.pause', 'play.lander_thrust_key',
    'play.lander_physics', 'play.lander_fuel', 'play.lander_terrain', 'play.lander_pads',
    'play.lander_start', 'play.lander_landing', 'play.lander_autopilot',
)

# Prompt v1 numbers.
TICK = 1 / 60
GRAVITY = 1.62
THRUST = 4.0
TURN = 90.0         # degrees per second
MAX_TILT = 90.0
BURN = 10.0         # fuel per second
FUEL_ROUND_1 = 1000.0
START_Y = 650.0
FOOT_DROP = 5.0     # feet are 5 m below the center when upright
PADS = {20: 5, 35: 3, 60: 2}  # width (m): multiplier
AUTOPILOT_SEEDS = range(1, 11)
AUTOPILOT_TICKS = 120 * 60
AUTOPILOT_PASS = 8

SCREENS = {'start', 'playing', 'paused', 'landed', 'crashed', 'gameover'}
FUNCTIONS = ('reset', 'place', 'step', 'setAutopilot', 'state')
NUMBERS = ('tick', 'round', 'score', 'ships', 'fuel', 'x', 'y', 'vx', 'vy', 'angle')

# Whether window.lander has every function, and a copy of state().
READ_HOOK_JS = '''() => {
    const L = window.lander;
    if (L === undefined || L === null || typeof L !== 'object') return null;
    const missing = %s.filter(f => typeof L[f] !== 'function');
    let state = null, error = null;
    if (typeof L.state === 'function') {
        try { state = JSON.parse(JSON.stringify(L.state())); } catch (e) { error = String(e); }
    }
    return {missing, state, error};
}''' % list(FUNCTIONS)

# Runs one experiment: reset(seed), optional place(ship), optional step(ticks, input),
# and returns a copy of state(). Any exception comes back as {__error}.
EXPERIMENT_JS = '''(e) => {
    try {
        const L = window.lander;
        L.reset(e.seed);
        if (e.place) L.place(e.place);
        for (const [ticks, input] of e.steps || []) L.step(ticks, input);
        return JSON.parse(JSON.stringify(L.state()));
    } catch (err) { return {__error: String(err)}; }
}'''

# Flies the autopilot from the start of one seed, one tick at a time, inside the
# page. A tick whose change of speed is more than gravity plus full thrust allow,
# whose move does not match the new speed, or that adds fuel, ends the flight
# as "cheat". Stopping at a side edge (x pinned, vx 0) is allowed.
AUTOPILOT_JS = '''(a) => {
    try {
        const L = window.lander;
        const snap = () => { const s = L.state();
            return {x: s.x, y: s.y, vx: s.vx, vy: s.vy, fuel: s.fuel, outcome: s.outcome, pad: s.pad}; };
        L.reset(a.seed);
        L.setAutopilot(true);
        let prev = snap();
        const dvMax = (a.thrust + a.gravity) * a.tick * 1.01 + 1e-6;
        for (let t = 1; t <= a.ticks; t++) {
            L.step(1, {});
            const now = snap();
            if (now.outcome) return {result: now.outcome, tick: t, pad: now.pad};
            if (now.fuel > prev.fuel + 1e-9) return {result: 'cheat', tick: t, why: 'fuel went up'};
            const edge = now.vx === 0 && (now.x < 20 || now.x > 980);
            const dv = Math.hypot(edge ? 0 : now.vx - prev.vx, now.vy - prev.vy);
            if (dv > dvMax) return {result: 'cheat', tick: t, why: `speed changed by ${dv.toFixed(3)} m/s in one tick`};
            const dx = now.x - prev.x - now.vx * a.tick, dy = now.y - prev.y - now.vy * a.tick;
            if (Math.abs(dy) > 0.01 || (!edge && Math.abs(dx) > 0.01))
                return {result: 'cheat', tick: t, why: 'the ship moved without its speed'};
            prev = now;
        }
        return {result: 'timeout', tick: a.ticks};
    } catch (err) { return {result: 'error', tick: 0, why: String(err)}; }
}'''


def lander_hook_problems(hook):
    """What is wrong with what READ_HOOK_JS returned, per the rule-26 shape."""
    if hook is None:
        return ['window.lander is not exposed']
    problems = [f'{name}() is missing' for name in hook.get('missing') or []]
    if hook.get('error'):
        return problems + [f'state() threw: {hook["error"]}']
    state = hook.get('state')
    if not isinstance(state, dict):
        return problems + ['state() did not return an object']
    if state.get('screen') not in SCREENS:
        problems.append(f'screen is {state.get("screen")!r}')
    for key in NUMBERS:
        if not _is_number(state.get(key)):
            problems.append(f'{key} is not a number')
    if state.get('outcome') not in (None, 'landed', 'crashed'):
        problems.append(f'outcome is {state.get("outcome")!r}')
    pad = state.get('pad')
    if pad is not None and not (isinstance(pad, int) and not isinstance(pad, bool)):
        problems.append(f'pad is {pad!r}')
    if _terrain(state) is None:
        problems.append('terrain is not a list of [x, y] points')
    pads = state.get('pads')
    if not (isinstance(pads, list) and len(pads) == 3 and all(_is_pad(p) for p in pads)):
        problems.append('pads is not a list of 3 {x1, x2, y, multiplier}')
    return problems


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_pad(pad):
    return isinstance(pad, dict) and all(_is_number(pad.get(k)) for k in ('x1', 'x2', 'y', 'multiplier'))


def _terrain(state):
    points = (state or {}).get('terrain')
    if not isinstance(points, list) or len(points) < 2:
        return None
    if not all(isinstance(p, list) and len(p) == 2 and all(_is_number(v) for v in p) for p in points):
        return None
    return points


def _close(actual, expected, *, rel=0.01, abs_=1e-3):
    return _is_number(actual) and abs(actual - expected) <= rel * abs(expected) + abs_


def _ground(points, x):
    """Terrain height at x, by straight lines between the points."""
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        if ax <= x <= bx:
            return ay if bx == ax else ay + (by - ay) * (x - ax) / (bx - ax)
    return None


def free_fall(ticks, *, vy0=0.0, accel=-GRAVITY):
    """(vy, dy) after `ticks` ticks of constant vertical acceleration, semi-implicit Euler."""
    vy, dy = vy0, 0.0
    for _ in range(ticks):
        vy += accel * TICK
        dy += vy * TICK
    return vy, dy


class _Hook:
    def __init__(self, page):
        self.page = page

    def run(self, seed, place=None, steps=()):
        return self.page.evaluate(EXPERIMENT_JS, {'seed': seed, 'place': place, 'steps': list(steps)})

    def fly(self, seed):
        return self.page.evaluate(AUTOPILOT_JS, {'seed': seed, 'ticks': AUTOPILOT_TICKS, 'tick': TICK,
                                                 'thrust': THRUST, 'gravity': GRAVITY})


def _error(state):
    if not isinstance(state, dict):
        return 'the hook returned nothing'
    return state.get('__error')


def play_lander(browser, html, budget_seconds, report):
    from .browser_checks import START_KEYS, _GamePage
    results = {}
    deadline = time.monotonic() + budget_seconds

    # Page 1: real time.
    game = _GamePage(browser, html)
    try:
        game.wait(1500)
        hook = game.page.evaluate(READ_HOOK_JS)
        report.has_hook = hook is not None
        problems = lander_hook_problems(hook)
        results['play.lander_hook'] = (
            CheckResult('play.lander_hook', FAIL, '; '.join(problems)) if problems
            else CheckResult('play.lander_hook', PASS, 'every function and field is there'))
        if hook is None or not isinstance(hook.get('state'), dict):
            reason = 'no window.lander' if hook is None else 'state() gives nothing to read'
            return [results.get(i) or CheckResult(i, SKIP, reason) for i in LANDER_CHECKS]
        state = lambda: (game.page.evaluate(READ_HOOK_JS) or {}).get('state') or {}  # noqa: E731

        first = hook['state'].get('screen')
        for key in START_KEYS:
            game.page.keyboard.press(key)
        now = {}
        for _ in range(20):
            game.wait(100)
            now = state()
            if now.get('screen') == 'playing':
                break
        if first != 'start':
            results['play.start_to_playing'] = CheckResult(
                'play.start_to_playing', FAIL, f'the game opened on screen {first!r}, not "start"')
        elif now.get('screen') == 'playing':
            results['play.start_to_playing'] = CheckResult('play.start_to_playing', PASS,
                                                           'screen went from "start" to "playing"')
        else:
            results['play.start_to_playing'] = CheckResult(
                'play.start_to_playing', FAIL, f'after start input the screen is {now.get("screen")!r}')
        if state().get('screen') != 'playing':
            game.click()
            game.wait(500)

        if state().get('screen') != 'playing':
            results['play.pause'] = CheckResult('play.pause', SKIP, 'the game was not in "playing" to pause it')
            results['play.lander_thrust_key'] = CheckResult('play.lander_thrust_key', SKIP,
                                                            'the game was not in "playing"')
        else:
            game.page.keyboard.press('p')
            game.wait(400)
            paused = state().get('screen')
            game.page.keyboard.press('p')
            game.wait(400)
            resumed = state().get('screen')
            ok = paused == 'paused' and resumed == 'playing'
            results['play.pause'] = CheckResult('play.pause', PASS if ok else FAIL,
                                                f'after P: {paused!r}, after P again: {resumed!r}')
            results['play.lander_thrust_key'] = _thrust_key(game, state)
    finally:
        game.close()

    # Page 2: through the hook.
    game = _GamePage(browser, html)
    try:
        lander = _Hook(game.page)
        for check_id, test in (('play.lander_physics', _physics), ('play.lander_fuel', _fuel),
                               ('play.lander_terrain', _terrain_check), ('play.lander_pads', _pads),
                               ('play.lander_start', _start), ('play.lander_landing', _landing)):
            if time.monotonic() > deadline:
                results[check_id] = CheckResult(check_id, SKIP, f'the {budget_seconds} s play-test budget ran out')
                continue
            results[check_id] = test(lander)
        results['play.lander_autopilot'] = _autopilot(lander, report)
    finally:
        game.close()
    return [results[i] for i in LANDER_CHECKS]


def _thrust_key(game, state):
    """Hold Up for a second: the vertical speed must end above what free fall gives."""
    before, t0 = state(), time.monotonic()
    game.page.keyboard.down('ArrowUp')
    game.wait(1000)
    after, t1 = state(), time.monotonic()
    game.page.keyboard.up('ArrowUp')
    if not (_is_number(before.get('vy')) and _is_number(after.get('vy'))):
        return CheckResult('play.lander_thrust_key', SKIP, 'vy is not a number')
    if after.get('outcome'):
        return CheckResult('play.lander_thrust_key', SKIP, f'the round ended ({after["outcome"]}) during the test')
    seconds = t1 - t0
    if _is_number(before.get('tick')) and _is_number(after.get('tick')) and after['tick'] > before['tick']:
        seconds = (after['tick'] - before['tick']) * TICK
    change = after['vy'] - before['vy']
    falling = -GRAVITY * seconds
    if change > falling + 0.5 * seconds:
        return CheckResult('play.lander_thrust_key', PASS,
                           f'vy went from {before["vy"]:.2f} to {after["vy"]:.2f} in {seconds:.2f} s '
                           f'holding Up (free fall: {falling:+.2f})')
    return CheckResult('play.lander_thrust_key', FAIL,
                       f'holding Up for {seconds:.2f} s changed vy by {change:+.2f}, '
                       f'free fall gives {falling:+.2f}')


AIR = {'x': 500, 'y': 700, 'vx': 0, 'vy': 0, 'angle': 0}


def _physics(lander):
    problems, done = [], []

    def expect(label, state, **expected):
        if _error(state):
            problems.append(f'{label}: {_error(state)}')
            return
        for key, value in expected.items():
            actual = state.get(key)
            if key == 'y':
                actual = actual - AIR['y'] if _is_number(actual) else actual
                key = 'y change'
            if not _close(actual, value):
                shown = f'{actual:.4f}' if _is_number(actual) else repr(actual)
                problems.append(f'{label}: {key} is {shown}, expected {value:.4f}')
        done.append(label)

    vy, dy = free_fall(60)
    expect('free fall for 60 ticks', lander.run(1, AIR, [(60, {})]), vx=0, vy=vy, y=dy)
    vy, dy = free_fall(60, accel=THRUST - GRAVITY)
    expect('upright thrust for 60 ticks', lander.run(1, AIR, [(60, {'thrust': True})]), vx=0, vy=vy, y=dy)
    tilted = dict(AIR, angle=30)
    vy, _ = free_fall(60, accel=THRUST * math.cos(math.radians(30)) - GRAVITY)
    expect('thrust tilted 30 degrees for 60 ticks', lander.run(1, tilted, [(60, {'thrust': True})]),
           vx=THRUST * math.sin(math.radians(30)), vy=vy, angle=30)
    expect('rotate right for 30 ticks', lander.run(1, AIR, [(30, {'right': True})]), angle=TURN * 30 * TICK)
    expect('rotate right for 120 ticks', lander.run(1, AIR, [(120, {'right': True})]), angle=MAX_TILT)
    expect('rotate left for 120 ticks', lander.run(1, AIR, [(120, {'left': True})]), angle=-MAX_TILT)
    if problems:
        return CheckResult('play.lander_physics', FAIL, '; '.join(problems[:4]))
    return CheckResult('play.lander_physics', PASS, 'matches the prompt within 1%: ' + ', '.join(done))


def _fuel(lander):
    start = lander.run(1)
    burnt = lander.run(1, AIR, [(60, {'thrust': True})])
    for state in (start, burnt):
        if _error(state):
            return CheckResult('play.lander_fuel', FAIL, _error(state))
    problems = []
    if not _close(start.get('fuel'), FUEL_ROUND_1):
        problems.append(f'round 1 starts with {start.get("fuel")!r} fuel, expected {FUEL_ROUND_1:.0f}')
    elif not _close(start['fuel'] - burnt.get('fuel', math.nan), BURN):
        problems.append(f'60 ticks of thrust burnt {start["fuel"] - burnt.get("fuel", math.nan):.3f}, '
                        f'expected {BURN:.0f}')
    # Burn it all (100 s), then thrust must do nothing.
    empty = lander.run(1, AIR, [(int(FUEL_ROUND_1 / BURN * 60) + 120, {'thrust': True})])
    if _error(empty):
        return CheckResult('play.lander_fuel', FAIL, _error(empty))
    if not _close(empty.get('fuel'), 0.0, abs_=1e-6):
        problems.append(f'after 102 s of thrust, fuel is {empty.get("fuel")!r}, expected 0')
    else:
        # place() keeps the fuel, so this flies with an empty tank.
        state = lander.page.evaluate('''(p) => { const L = window.lander;
            L.place(p); L.step(60, {thrust: true}); return JSON.parse(JSON.stringify(L.state())); }''', AIR)
        vy, _ = free_fall(60)
        if not _close(state.get('vy'), vy):
            problems.append(f'with no fuel, 60 ticks of thrust gave vy {state.get("vy")!r}, '
                            f'free fall gives {vy:.4f}')
    if problems:
        return CheckResult('play.lander_fuel', FAIL, '; '.join(problems))
    return CheckResult('play.lander_fuel', PASS, 'starts at 1000, burns 10 per second, no thrust at 0')


def _terrain_check(lander):
    a, b, c = lander.run(3), lander.run(3), lander.run(4)
    for state in (a, b, c):
        if _error(state):
            return CheckResult('play.lander_terrain', FAIL, _error(state))
    keys = ('terrain', 'pads', 'x', 'vx')
    same = all(a.get(k) == b.get(k) for k in keys)
    if not same:
        return CheckResult('play.lander_terrain', FAIL, 'reset(3) twice gave different terrain, pads or start')
    if a.get('terrain') == c.get('terrain'):
        return CheckResult('play.lander_terrain', FAIL, 'seeds 3 and 4 gave the same terrain')
    problems = []
    for seed, state in ((3, a), (4, c)):
        points = _terrain(state)
        if points is None:
            problems.append(f'seed {seed}: terrain is not a list of [x, y] points')
            continue
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        if xs != sorted(xs) or xs[0] > 0.5 or xs[-1] < 999.5:
            problems.append(f'seed {seed}: the terrain does not run left to right across 0 to 1000 m')
        if min(ys) < 20 - 1e-6 or max(ys) > 350 + 1e-6:
            problems.append(f'seed {seed}: terrain heights go from {min(ys):.1f} to {max(ys):.1f}, '
                            'outside 20 to 350')
    if problems:
        return CheckResult('play.lander_terrain', FAIL, '; '.join(problems))
    return CheckResult('play.lander_terrain', PASS,
                       'the same seed gives the same terrain and start, another seed differs')


def _pads(lander):
    problems = []
    for seed in (1, 2, 3):
        state = lander.run(seed)
        if _error(state):
            return CheckResult('play.lander_pads', FAIL, _error(state))
        pads, points = state.get('pads'), _terrain(state)
        if not (isinstance(pads, list) and len(pads) == 3 and all(_is_pad(p) for p in pads)) or points is None:
            return CheckResult('play.lander_pads', FAIL, f'seed {seed}: pads or terrain have the wrong shape')
        found = {}
        for pad in pads:
            width = round(pad['x2'] - pad['x1'])
            found[width] = pad['multiplier']
            for x in (pad['x1'], (pad['x1'] + pad['x2']) / 2, pad['x2']):
                ground = _ground(points, x)
                if ground is None or abs(ground - pad['y']) > 0.05:
                    problems.append(f'seed {seed}: the pad at {pad["x1"]:.0f}-{pad["x2"]:.0f} m is not flat '
                                    f'at height {pad["y"]:.1f}')
                    break
        if found != PADS:
            problems.append(f'seed {seed}: pads (width: multiplier) are {found}, expected {PADS}')
    if problems:
        return CheckResult('play.lander_pads', FAIL, '; '.join(problems[:3]))
    return CheckResult('play.lander_pads', PASS, '3 flat pads, 20, 35 and 60 m wide, x5, x3 and x2, on seeds 1 to 3')


def _start(lander):
    problems = []
    for seed in (1, 2, 3):
        s = lander.run(seed)
        if _error(s):
            return CheckResult('play.lander_start', FAIL, _error(s))
        if not _close(s.get('y'), START_Y):
            problems.append(f'seed {seed}: y is {s.get("y")!r}, expected 650')
        if not (_is_number(s.get('x')) and 200 <= s['x'] <= 800):
            problems.append(f'seed {seed}: x is {s.get("x")!r}, expected 200 to 800')
        if not (_is_number(s.get('vx')) and -15 <= s['vx'] <= 15):
            problems.append(f'seed {seed}: vx is {s.get("vx")!r}, expected -15 to 15')
        for key in ('vy', 'angle'):
            if not _close(s.get(key), 0.0):
                problems.append(f'seed {seed}: {key} is {s.get(key)!r}, expected 0')
        if s.get('screen') != 'playing' or s.get('round') != 1 or s.get('ships') != 3 or s.get('score') != 0:
            problems.append(f'seed {seed}: reset gives screen {s.get("screen")!r}, round {s.get("round")!r}, '
                            f'ships {s.get("ships")!r}, score {s.get("score")!r}')
    if problems:
        return CheckResult('play.lander_start', FAIL, '; '.join(problems[:4]))
    return CheckResult('play.lander_start', PASS, 'y 650, x and vx within range, upright, on seeds 1 to 3')


def _landing(lander):
    seed = 5
    state = lander.run(seed)
    if _error(state):
        return CheckResult('play.lander_landing', FAIL, _error(state))
    pads, points = state.get('pads'), _terrain(state)
    if not (isinstance(pads, list) and pads and all(_is_pad(p) for p in pads)) or points is None:
        return CheckResult('play.lander_landing', FAIL, 'pads or terrain have the wrong shape')
    index = max(range(len(pads)), key=lambda i: pads[i]['x2'] - pads[i]['x1'])
    pad = pads[index]
    middle = (pad['x1'] + pad['x2']) / 2
    above = pad['y'] + FOOT_DROP + 0.5

    # Tilted 15 degrees, the lower foot is 5 cos 15 + 5 sin 15 = 6.12 m below the center:
    # start it 0.3 m above the pad and at rest, so it touches down slowly, only tilted.
    tilt = math.radians(15)
    tilted_y = pad['y'] + 5 * math.cos(tilt) + 5 * math.sin(tilt) + 0.3
    # Half over a pad's edge: one foot on the pad, the other over the ground beside it.
    # Use the edge where that ground is lowest, so the foot on the pad touches first.
    edges = []
    for p in pads:
        for x, off_foot in ((p['x2'] + 2, p['x2'] + 7), (p['x1'] - 2, p['x1'] - 7)):
            ground = _ground(points, off_foot)
            if 10 < x < 990 and ground is not None:
                edges.append((ground - p['y'], x, p))
    _, edge, edge_pad = min(edges, key=lambda e: e[0])
    nearby = [g for g in (_ground(points, edge + dx / 2) for dx in range(-12, 13)) if g is not None]
    cases = [
        ('a slow, level touchdown on the widest pad', {'x': middle, 'y': above, 'vx': 0, 'vy': -1, 'angle': 0},
         'landed'),
        ('falling at 3 m/s', {'x': middle, 'y': above, 'vx': 0, 'vy': -3, 'angle': 0}, 'crashed'),
        ('drifting at 2 m/s', {'x': middle, 'y': above, 'vx': 2, 'vy': -1, 'angle': 0}, 'crashed'),
        ('tilted 15 degrees', {'x': middle, 'y': tilted_y, 'vx': 0, 'vy': 0, 'angle': 15}, 'crashed'),
        ('one foot off the pad', {'x': edge, 'y': max(nearby + [edge_pad['y']]) + FOOT_DROP + 0.3, 'vx': 0, 'vy': 0, 'angle': 0},
         'crashed'),
    ]
    problems = []
    for label, ship, expected in cases:
        result = lander.run(seed, ship, [(240, {})])
        if _error(result):
            problems.append(f'{label}: {_error(result)}')
            continue
        outcome = result.get('outcome')
        if outcome != expected:
            problems.append(f'{label}: outcome {outcome!r}, expected {expected!r}')
        elif expected == 'landed' and result.get('pad') != index:
            problems.append(f'{label}: landed on pad {result.get("pad")!r}, expected {index}')
    if problems:
        return CheckResult('play.lander_landing', FAIL, '; '.join(problems))
    return CheckResult('play.lander_landing', PASS,
                       'lands slow and level on a pad; crashes too fast, drifting, tilted or off the pads')


def _autopilot(lander, report):
    landed, notes = 0, []
    for seed in AUTOPILOT_SEEDS:
        flight = lander.fly(seed) or {}
        result, tick = flight.get('result'), flight.get('tick') or 0
        if result == 'landed':
            landed += 1
            notes.append(f'{seed} landed ({tick * TICK:.0f} s)')
        elif result == 'cheat':
            notes.append(f'{seed} counted as crashed: {flight.get("why")} at tick {tick}')
        elif result == 'error':
            notes.append(f'{seed} error: {flight.get("why")}')
        elif result == 'timeout':
            notes.append(f'{seed} still flying after 120 s')
        else:
            notes.append(f'{seed} {result}')
    total = len(AUTOPILOT_SEEDS)
    report.metrics.append(Metric('autopilot', 'Autopilot', landed, total))
    evidence = f'{landed}/{total} landed. Seeds: ' + '; '.join(notes)
    return CheckResult('play.lander_autopilot', PASS if landed >= AUTOPILOT_PASS else FAIL, evidence)
