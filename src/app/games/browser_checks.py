"""Headless-browser checks for a generated game: a smoke test, and play-tests
through the game's test hook. Which play-tests run is the game's choice
(play_tests in game.toml): "gamestate" (this module, window.gameState, the
default) or "lander" (lander_checks.py, window.lander).

The game is served from a fake origin with the gallery's own Content-Security-
Policy (views.GAME_CSP), so it runs under the same sandbox as on the site: no
network, no storage, an opaque origin. Needs the optional `eval` dependency
group (Playwright) and its Chromium; without them every check is skipped.
"""
import base64
import time
from dataclasses import dataclass, field
from pathlib import Path

from .evaluation import FAIL, PASS, SKIP, CheckResult
from .views import GAME_CSP

GAME_URL = 'https://game.invalid/index.html'
VIEWPORT = {'width': 900, 'height': 1000}
COVER_FILE = 'cover-shot.png'  # in screenshots_dir: the start screen, cropped to the canvas
START_DELAY_MS = 2000
SMOKE_CHECKS = ('smoke.loads', 'smoke.draws', 'smoke.reacts')
PLAY_CHECKS = ('play.hook_shape', 'play.start_to_playing', 'play.pause', 'play.moves',
               'play.eats_dots', 'play.enemies_leave_pen')
INSTALL_HINT = ('install the browser checks once, from src/app: '
                'uv sync --project .. --group eval, then '
                'uv run --project .. --group eval playwright install chromium')
ARROWS = ('ArrowLeft', 'ArrowUp', 'ArrowRight', 'ArrowDown')
START_KEYS = ('Space', 'Enter')

# The rule-25 shape of window.gameState (Pac-Man prompt v1).
SCREENS = {'start', 'playing', 'paused', 'dying', 'levelclear', 'gameover'}
DIRS = {'up', 'down', 'left', 'right', 'none'}
MODES = {'pen', 'scatter', 'chase', 'frightened', 'eaten'}

READ_STATE_JS = '''() => {
    const s = window.gameState;
    if (s === undefined || s === null || typeof s !== 'object') return null;
    try { return JSON.parse(JSON.stringify(s)); } catch (e) { return {__error: String(e)}; }
}'''

# Index of the largest canvas with a visible box on the page, or -1 if there is none.
LARGEST_CANVAS_JS = '''() => {
    let best = -1, bestArea = 0;
    document.querySelectorAll('canvas').forEach((c, i) => {
        const r = c.getBoundingClientRect();
        const area = r.width * r.height;
        if (area > bestArea) { best = i; bestArea = area; }
    });
    return best;
}'''

# Runs on a blank page, never in the game's page: counts distinct colours in a PNG.
COUNT_COLOURS_JS = '''async (b64) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + b64;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const g = c.getContext('2d');
    g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, c.width, c.height).data;
    const seen = new Set();
    for (let i = 0; i < d.length; i += 16) {
        seen.add((d[i] << 16) | (d[i + 1] << 8) | d[i + 2]);
        if (seen.size > 8) break;
    }
    return seen.size;
}'''


@dataclass
class BrowserReport:
    checks: list = field(default_factory=list)       # CheckResult
    screenshots: list = field(default_factory=list)  # Path
    cover_shot: Path | None = None  # the start screen cropped to the game's canvas
    hint: str = ''
    has_hook: bool = False
    metrics: list = field(default_factory=list)  # Metric

    def by_id(self):
        return {c.id: c for c in self.checks}


def _playwright_installed():
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return False
    return True


def _launch_problem():
    """None when Chromium starts; otherwise the error, first line only."""
    from playwright.sync_api import Error as PlaywrightError, sync_playwright
    try:
        with sync_playwright() as pw:
            pw.chromium.launch().close()
    except PlaywrightError as exc:
        return str(exc).splitlines()[0]
    return None


def _install_chromium():
    """Run `playwright install chromium` with this Python; True when it worked."""
    import subprocess
    import sys
    try:
        done = subprocess.run([sys.executable, '-m', 'playwright', 'install', 'chromium'], check=False)
    except OSError:
        return False
    return done.returncode == 0


def ensure_browser(on_install=None):
    """Make sure the headless browser starts, installing Chromium once if it is missing.

    Returns None when the browser is ready, otherwise a problem that ends with
    INSTALL_HINT. on_install() is called just before installing.
    """
    if not _playwright_installed():
        return f'Playwright is not installed; {INSTALL_HINT}'
    problem = _launch_problem()
    if problem and "Executable doesn't exist" in problem:
        if on_install:
            on_install()
        if _install_chromium():
            problem = _launch_problem()
    if problem:
        return f'the browser cannot start ({problem}); {INSTALL_HINT}'
    return None


def suite_checks(play_tests):
    """The check ids a play-test suite reports."""
    if play_tests == 'lander':
        from .lander_checks import LANDER_CHECKS
        return LANDER_CHECKS
    return PLAY_CHECKS


def _run_suite(play_tests, browser, html, budget_seconds, report):
    if play_tests == 'lander':
        from .lander_checks import play_lander
        return play_lander(browser, html, budget_seconds, report)
    return _play(browser, html, budget_seconds, report)


def _skipped(ids, reason):
    return [CheckResult(i, SKIP, reason) for i in ids]


def skipped_report(play_tests, reason):
    """A report with every smoke and play check skipped, for runs without the browser."""
    return BrowserReport(_skipped(SMOKE_CHECKS + suite_checks(play_tests), reason))


def run_browser_checks(html, screenshots_dir, *, play_tests='gamestate', play_budget_seconds=60):
    """Smoke-test the game and play-test it with its suite, if it has that suite's hook."""
    all_checks = SMOKE_CHECKS + suite_checks(play_tests)
    try:
        from playwright.sync_api import Error as PlaywrightError, sync_playwright
    except ImportError:
        return BrowserReport(_skipped(all_checks, 'Playwright is not installed'),
                             hint=INSTALL_HINT)
    html = html.decode('utf-8', 'replace') if isinstance(html, bytes) else html
    screenshots_dir = Path(screenshots_dir)
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    try:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except PlaywrightError as exc:
                reason = f'Chromium could not start: {str(exc).splitlines()[0]}'
                return BrowserReport(_skipped(all_checks, reason), hint=INSTALL_HINT)
            try:
                report = BrowserReport()
                report.checks += _smoke(browser, html, screenshots_dir, report)
                report.checks += _run_suite(play_tests, browser, html, play_budget_seconds, report)
                return report
            finally:
                browser.close()
    except PlaywrightError as exc:
        return BrowserReport(_skipped(all_checks, f'browser error: {exc}'))


class _GamePage:
    """One fresh page with the game loaded under the gallery's sandbox."""

    def __init__(self, browser, html):
        self.page = browser.new_page(viewport=VIEWPORT)
        self.errors, self.blocked = [], []
        self.page.on('pageerror', lambda exc: self.errors.append(str(exc).splitlines()[0][:200]))
        self.page.on('console', self._console)
        self.page.route('**/*', lambda route: self._route(route, html))
        self.page.goto(GAME_URL, wait_until='load')

    def _console(self, message):
        if message.type == 'error' and 'Content Security Policy' in message.text:
            self.blocked.append(message.text[:200])

    def _route(self, route, html):
        if route.request.url == GAME_URL:
            route.fulfill(status=200, body=html, headers={
                'content-type': 'text/html; charset=utf-8',
                'content-security-policy': GAME_CSP,
            })
        else:  # the CSP should already stop these; never reach the network anyway
            self.blocked.append(f'request to {route.request.url}')
            route.abort()

    def wait(self, ms):
        self.page.wait_for_timeout(ms)

    def start(self):
        # Keys only: a click would move the mouse, and many games then let the
        # mouse take over the paddle or hero, so later arrow keys seem dead.
        for key in START_KEYS:
            self.page.keyboard.press(key)

    def click(self):
        self.page.mouse.click(VIEWPORT['width'] // 2, VIEWPORT['height'] // 2)

    def hold(self, key, ms):
        self.page.keyboard.down(key)
        self.wait(ms)
        self.page.keyboard.up(key)

    def state(self):
        return self.page.evaluate(READ_STATE_JS)

    def close(self):
        self.page.close()


def _colours(browser, png):
    page = browser.new_page()
    try:
        return page.evaluate(COUNT_COLOURS_JS, base64.b64encode(png).decode('ascii'))
    finally:
        page.close()


def _smoke(browser, html, screenshots_dir, report):
    game = _GamePage(browser, html)
    try:
        shots = {}

        def shot(name):
            path = screenshots_dir / f'{name}.png'
            shots[name] = game.page.screenshot(path=str(path))
            report.screenshots.append(path)

        game.wait(START_DELAY_MS)
        shot('01-start')
        report.cover_shot = _cover(game.page, screenshots_dir / COVER_FILE)
        game.start()
        game.wait(1000)
        shot('02-started')
        if shots['02-started'] == shots['01-start']:
            game.click()  # only for games the keys did not start
            game.wait(1000)
            shot('02-started')
        for key in ARROWS:
            game.hold(key, 500)
        shot('03-moved')
        game.page.keyboard.press('p')
        game.wait(500)
        shot('04-paused')

        problems = game.errors + game.blocked
        loads = (CheckResult('smoke.loads', FAIL, '; '.join(problems[:3])) if problems
                 else CheckResult('smoke.loads', PASS, 'no uncaught errors or blocked requests'))
        colours = _colours(browser, shots['01-start'])
        draws = (CheckResult('smoke.draws', PASS, f'start screen shows {colours}+ colours') if colours > 1
                 else CheckResult('smoke.draws', FAIL, 'the start screen is a single flat colour'))
        changed = shots['02-started'] != shots['01-start'] or shots['03-moved'] != shots['01-start']
        reacts = (CheckResult('smoke.reacts', PASS, 'the picture changed after start and arrow input')
                  if changed else CheckResult('smoke.reacts', FAIL, 'the picture never changed after input'))
        return [loads, draws, reacts]
    finally:
        game.close()


def _cover(page, path):
    """Save the current frame cropped to the largest canvas (the viewport without one).

    Returns the path, or None if the picture could not be taken.
    """
    from playwright.sync_api import Error as PlaywrightError
    try:
        index = page.evaluate(LARGEST_CANVAS_JS)
        if isinstance(index, int) and index >= 0:
            page.locator('canvas').nth(index).screenshot(path=str(path))
        else:
            page.screenshot(path=str(path))
    except PlaywrightError:
        return None
    return path


def capture_cover(html, path):
    """Load the game under the gallery sandbox and save only its start-screen picture.

    Returns (path or None, problem). problem is INSTALL_HINT when the browser is missing.
    """
    try:
        from playwright.sync_api import Error as PlaywrightError, sync_playwright
    except ImportError:
        return None, INSTALL_HINT
    html = html.decode('utf-8', 'replace') if isinstance(html, bytes) else html
    try:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except PlaywrightError:
                return None, INSTALL_HINT
            try:
                game = _GamePage(browser, html)
                try:
                    game.wait(START_DELAY_MS)
                    shot = _cover(game.page, Path(path))
                finally:
                    game.close()
            finally:
                browser.close()
    except PlaywrightError as exc:
        return None, f'browser error: {str(exc).splitlines()[0]}'
    return (shot, '') if shot else (None, 'the picture could not be taken')


def hook_problems(state):
    """What is wrong with a window.gameState value, per the rule-25 shape."""
    if state is None:
        return ['window.gameState is not exposed']
    if '__error' in state:
        return [f'window.gameState cannot be read: {state["__error"]}']
    problems = []
    if state.get('screen') not in SCREENS:
        problems.append(f'screen is {state.get("screen")!r}')
    for key in ('score', 'highScore', 'lives', 'level', 'dotsLeft'):
        if not _is_number(state.get(key)):
            problems.append(f'{key} is not a number')
    hero = state.get('hero')
    if not isinstance(hero, dict):
        problems.append('hero is missing')
    else:
        if not (_is_number(hero.get('col')) and _is_number(hero.get('row'))):
            problems.append('hero.col/row are not numbers')
        if hero.get('dir') not in DIRS:
            problems.append(f'hero.dir is {hero.get("dir")!r}')
    enemies = state.get('enemies')
    if not isinstance(enemies, list) or len(enemies) != 4:
        problems.append('enemies is not a list of 4')
    else:
        for i, enemy in enumerate(enemies):
            if not isinstance(enemy, dict):
                problems.append(f'enemies[{i}] is not an object')
                continue
            if not (_is_number(enemy.get('col')) and _is_number(enemy.get('row'))):
                problems.append(f'enemies[{i}].col/row are not numbers')
            if enemy.get('mode') not in MODES:
                problems.append(f'enemies[{i}].mode is {enemy.get("mode")!r}')
    return problems


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _tile(state):
    hero = (state or {}).get('hero')
    if isinstance(hero, dict) and _is_number(hero.get('col')) and _is_number(hero.get('row')):
        return (round(hero['col']), round(hero['row']))
    return None


def _modes(state):
    enemies = (state or {}).get('enemies')
    if not isinstance(enemies, list):
        return None
    modes = [e.get('mode') for e in enemies if isinstance(e, dict)]
    return modes or None


def _play(browser, html, budget_seconds, report):
    game = _GamePage(browser, html)
    try:
        game.wait(1500)
        first = game.state()
        report.has_hook = first is not None
        problems = hook_problems(first)
        results = {'play.hook_shape': (
            CheckResult('play.hook_shape', FAIL, '; '.join(problems)) if problems
            else CheckResult('play.hook_shape', PASS, 'every field has an allowed value'))}
        if first is None:
            for check_id in PLAY_CHECKS[1:]:
                results[check_id] = CheckResult(check_id, SKIP, 'no window.gameState')
            return [results[i] for i in PLAY_CHECKS]

        deadline = time.monotonic() + budget_seconds
        observed = {'enemy_left': None}

        def watch(state):
            modes = _modes(state)
            if modes and observed['enemy_left'] is None and any(m != 'pen' for m in modes):
                observed['enemy_left'] = f'enemy modes became {modes}'

        def out_of_time(check_id):
            if time.monotonic() > deadline:
                results[check_id] = CheckResult(check_id, SKIP, f'the {budget_seconds} s play-test budget ran out')
                return True
            return False

        # Start screen, then playing.
        screen = first.get('screen')
        if screen is None:
            results['play.start_to_playing'] = CheckResult('play.start_to_playing', SKIP, 'no screen field')
        else:
            game.start()
            now = None
            for _ in range(20):
                game.wait(100)
                now = game.state() or {}
                watch(now)
                if now.get('screen') == 'playing':
                    break
            if screen != 'start':
                results['play.start_to_playing'] = CheckResult(
                    'play.start_to_playing', FAIL, f'the game opened on screen {screen!r}, not "start"')
            elif now.get('screen') == 'playing':
                results['play.start_to_playing'] = CheckResult(
                    'play.start_to_playing', PASS, 'screen went from "start" to "playing"')
            else:
                results['play.start_to_playing'] = CheckResult(
                    'play.start_to_playing', FAIL, f'after start input the screen is {now.get("screen")!r}')
        if screen is not None and (game.state() or {}).get('screen') != 'playing':
            game.click()  # one more try, for a game that only starts on a click
            game.wait(500)

        # Movement.
        if _tile(first) is None:
            results['play.moves'] = CheckResult('play.moves', SKIP, 'no hero.col/row')
        elif not out_of_time('play.moves'):
            start_tile, moved = _tile(game.state()), None
            for key in ARROWS * 2:
                game.page.keyboard.down(key)
                for _ in range(7):
                    game.wait(100)
                    state = game.state()
                    watch(state)
                    if _tile(state) not in (None, start_tile):
                        moved = f'hero went from tile {start_tile} to {_tile(state)} holding {key}'
                        break
                game.page.keyboard.up(key)
                if moved:
                    break
            results['play.moves'] = (CheckResult('play.moves', PASS, moved) if moved else
                                     CheckResult('play.moves', FAIL, 'the hero tile never changed while arrows were held'))

        # Eating dots.
        if not _is_number(first.get('dotsLeft')):
            results['play.eats_dots'] = CheckResult('play.eats_dots', SKIP, 'no dotsLeft')
        elif not out_of_time('play.eats_dots'):
            before, eaten = game.state().get('dotsLeft'), None
            stop = time.monotonic() + 10
            keys = iter(ARROWS * 10)
            while time.monotonic() < stop and not eaten:
                key = next(keys)
                game.page.keyboard.down(key)
                for _ in range(5):
                    game.wait(100)
                    state = game.state() or {}
                    watch(state)
                    if _is_number(state.get('dotsLeft')) and _is_number(before) and state['dotsLeft'] < before:
                        eaten = f'dotsLeft went from {before} to {state["dotsLeft"]}'
                        break
                game.page.keyboard.up(key)
            results['play.eats_dots'] = (CheckResult('play.eats_dots', PASS, eaten) if eaten else
                                         CheckResult('play.eats_dots', FAIL, 'dotsLeft did not go down in 10 s of moving'))

        # Enemies leaving the pen (watched all along; wait up to 20 s in total).
        if _modes(first) is None:
            results['play.enemies_leave_pen'] = CheckResult('play.enemies_leave_pen', SKIP, 'no enemies modes')
        elif not out_of_time('play.enemies_leave_pen'):
            stop = time.monotonic() + 20
            while observed['enemy_left'] is None and time.monotonic() < stop:
                game.wait(250)
                watch(game.state())
            results['play.enemies_leave_pen'] = (
                CheckResult('play.enemies_leave_pen', PASS, observed['enemy_left']) if observed['enemy_left']
                else CheckResult('play.enemies_leave_pen', FAIL, 'every enemy stayed in "pen" for 20 s'))

        # Pause and resume.
        if screen is None:
            results['play.pause'] = CheckResult('play.pause', SKIP, 'no screen field')
        elif not out_of_time('play.pause'):
            if (game.state() or {}).get('screen') != 'playing':
                results['play.pause'] = CheckResult('play.pause', SKIP, 'the game was not in "playing" to pause it')
            else:
                game.page.keyboard.press('p')
                game.wait(400)
                paused = (game.state() or {}).get('screen')
                game.page.keyboard.press('p')
                game.wait(400)
                resumed = (game.state() or {}).get('screen')
                ok = paused == 'paused' and resumed == 'playing'
                results['play.pause'] = CheckResult(
                    'play.pause', PASS if ok else FAIL, f'after P: {paused!r}, after P again: {resumed!r}')
        return [results[i] for i in PLAY_CHECKS]
    finally:
        game.close()
