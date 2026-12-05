"""Browser checks against tiny fixture games. Skipped without Playwright and its Chromium."""
import shutil
import tempfile
import unittest
from pathlib import Path

from django.test import SimpleTestCase

from . import browser_checks
from .evaluation import FAIL, PASS, SKIP


def _browser_available():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    try:
        with sync_playwright() as pw:
            pw.chromium.launch().close()
    except Exception:
        return False
    return True


BROWSER = _browser_available()

WORKING_GAME = '''<!doctype html><html><body style="margin:0;background:#000">
<canvas id="c" width="448" height="576"></canvas>
<script>
const g = document.getElementById('c').getContext('2d');
let x = 100, started = false;
function draw() {
  g.fillStyle = '#000'; g.fillRect(0, 0, 448, 576);
  g.fillStyle = started ? '#ff0' : '#0af'; g.fillRect(x, 200, 40, 40);
}
addEventListener('keydown', e => {
  if (e.key === ' ' || e.key === 'Enter') started = true;
  if (e.key === 'ArrowRight') x += 10;
  if (e.key === 'ArrowLeft') x -= 10;
  draw();
});
draw();
</script></body></html>'''

# Like the Sonnet Arkanoid results: once the mouse moves, it overrides the arrow keys.
MOUSE_TAKEOVER_GAME = '''<!doctype html><html><body style="margin:0;background:#000">
<canvas id="c" width="448" height="576"></canvas>
<script>
const g = document.getElementById('c').getContext('2d');
let x = 100, mouse = null, keys = {};
addEventListener('mousemove', e => { mouse = e.clientX; });
addEventListener('mousedown', e => { mouse = e.clientX; });
addEventListener('keydown', e => { keys[e.key] = true; });
addEventListener('keyup', e => { keys[e.key] = false; });
(function frame() {
  if (mouse !== null) x = mouse; else { if (keys.ArrowRight) x += 4; if (keys.ArrowLeft) x -= 4; }
  g.fillStyle = '#000'; g.fillRect(0, 0, 448, 576);
  g.fillStyle = '#0f0'; g.fillRect(x, 500, 60, 10);
  requestAnimationFrame(frame);
})();
</script></body></html>'''

THROWING_GAME ='''<!doctype html><html><body><canvas id="c"></canvas>
<script>undefinedFunctionCall();</script></body></html>'''

EXTERNAL_GAME = '''<!doctype html><html><body><canvas id="c"></canvas>
<script src="https://cdn.example.com/engine.js"></script>
<script>document.body.style.background = '#123';</script></body></html>'''

# Implements the Pac-Man rule-25 hook with fake behaviour.
HOOKED_GAME = '''<!doctype html><html><body style="margin:0;background:#111">
<canvas id="c" width="448" height="576"></canvas>
<script>
const g = document.getElementById('c').getContext('2d');
const s = { screen: 'start', score: 0, highScore: 0, lives: 3, level: 1, dotsLeft: 240,
            hero: { col: 13, row: 26, dir: 'none' },
            enemies: [0, 1, 2, 3].map(i => ({ col: 12 + i, row: 14, mode: 'pen' })) };
window.gameState = s;
let playingSince = 0, held = null;
const dirs = { ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down' };
function begin() { if (s.screen === 'start') { s.screen = 'playing'; playingSince = performance.now(); } }
addEventListener('click', begin);
addEventListener('keydown', e => {
  if (e.key === ' ' || e.key === 'Enter') begin();
  if (e.key === 'p' || e.key === 'Escape') {
    if (s.screen === 'playing') s.screen = 'paused'; else if (s.screen === 'paused') s.screen = 'playing';
  }
  if (dirs[e.key]) { held = e.key; s.hero.dir = dirs[e.key]; }
});
addEventListener('keyup', e => { if (e.key === held) held = null; });
setInterval(() => {
  if (s.screen !== 'playing') return;
  if (held) {
    if (held === 'ArrowLeft') s.hero.col -= 1;
    if (held === 'ArrowRight') s.hero.col += 1;
    s.dotsLeft -= 1; s.score += 10;
  }
  if (performance.now() - playingSince > 1000) s.enemies.forEach(e => e.mode = 'scatter');
}, 150);
(function frame() {
  g.fillStyle = '#111'; g.fillRect(0, 0, 448, 576);
  g.fillStyle = '#fd0'; g.fillRect(s.hero.col * 16, s.hero.row * 16, 16, 16);
  requestAnimationFrame(frame);
})();
</script></body></html>'''


# No canvas: the game is drawn with DOM elements.
DOM_GAME = '''<!doctype html><html><body style="margin:0;background:#024">
<h1 style="color:#fff">Block Party</h1><div style="width:50px;height:50px;background:#f80"></div>
</body></html>'''


def png_size(path):
    data = Path(path).read_bytes()
    assert data[:8] == b'\x89PNG\r\n\x1a\n', 'not a PNG'
    return int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')


@unittest.skipUnless(BROWSER, 'Playwright or its Chromium is not installed')
class CoverShotTests(SimpleTestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def test_smoke_test_crops_the_start_screen_to_the_canvas(self):
        report = browser_checks.run_browser_checks(WORKING_GAME, self.dir, play_budget_seconds=1)
        self.assertEqual(report.cover_shot, self.dir / browser_checks.COVER_FILE)
        self.assertEqual(png_size(report.cover_shot), (448, 576))
        self.assertNotIn(report.cover_shot, report.screenshots)  # the judge gets the same shots as before

    def test_game_without_a_canvas_gets_the_viewport(self):
        path, problem = browser_checks.capture_cover(DOM_GAME, self.dir / 'shot.png')
        self.assertEqual(problem, '')
        self.assertEqual(png_size(path), (browser_checks.VIEWPORT['width'], browser_checks.VIEWPORT['height']))

    def test_capture_cover_alone_matches_the_canvas(self):
        path, problem = browser_checks.capture_cover(WORKING_GAME.encode(), self.dir / 'shot.png')
        self.assertEqual((problem, png_size(path)), ('', (448, 576)))


@unittest.skipUnless(BROWSER, 'Playwright or its Chromium is not installed')
class BrowserCheckTests(SimpleTestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def run_checks(self, html, budget=60):
        return browser_checks.run_browser_checks(html, self.dir, play_budget_seconds=budget).by_id()

    def test_working_game(self):
        checks = self.run_checks(WORKING_GAME)
        self.assertEqual(checks['smoke.loads'].status, PASS, checks['smoke.loads'].evidence)
        self.assertEqual(checks['smoke.draws'].status, PASS)
        self.assertEqual(checks['smoke.reacts'].status, PASS)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()),
                         ['01-start.png', '02-started.png', '03-moved.png', '04-paused.png', 'cover-shot.png'])
        # No hook: the shape check fails, every other play-test is skipped.
        self.assertEqual(checks['play.hook_shape'].status, FAIL)
        for check_id in browser_checks.PLAY_CHECKS[1:]:
            self.assertEqual(checks[check_id].status, SKIP, check_id)

    def test_keys_are_tried_before_any_click(self):
        # The arrows must still move the paddle: no click moved the mouse first.
        checks = self.run_checks(MOUSE_TAKEOVER_GAME)
        self.assertEqual(checks['smoke.reacts'].status, PASS)
        self.assertNotEqual((self.dir / '03-moved.png').read_bytes(), (self.dir / '01-start.png').read_bytes())

    def test_game_that_throws_on_load(self):
        checks = self.run_checks(THROWING_GAME)
        self.assertEqual(checks['smoke.loads'].status, FAIL)
        self.assertIn('undefinedFunctionCall', checks['smoke.loads'].evidence)
        self.assertEqual(checks['smoke.draws'].status, FAIL)

    def test_external_script_is_blocked_like_in_the_gallery(self):
        checks = self.run_checks(EXTERNAL_GAME)
        self.assertEqual(checks['smoke.loads'].status, FAIL)
        self.assertIn('Content Security Policy', checks['smoke.loads'].evidence)

    def test_hooked_game_passes_every_play_test(self):
        report = browser_checks.run_browser_checks(HOOKED_GAME, self.dir)
        self.assertTrue(report.has_hook)
        checks = report.by_id()
        for check_id in browser_checks.PLAY_CHECKS:
            with self.subTest(check=check_id):
                self.assertEqual(checks[check_id].status, PASS, checks[check_id].evidence)


class HookShapeTests(SimpleTestCase):
    def good_state(self):
        return {'screen': 'start', 'score': 0, 'highScore': 0, 'lives': 3, 'level': 1, 'dotsLeft': 240,
                'hero': {'col': 13, 'row': 26, 'dir': 'none'},
                'enemies': [{'col': 1, 'row': 1, 'mode': 'pen'} for _ in range(4)]}

    def test_good_shape(self):
        self.assertEqual(browser_checks.hook_problems(self.good_state()), [])

    def test_problems_are_named(self):
        state = self.good_state()
        state['screen'] = 'menu'
        state['lives'] = '3'
        state['hero']['dir'] = 'north'
        state['enemies'] = state['enemies'][:3]
        problems = browser_checks.hook_problems(state)
        self.assertEqual(len(problems), 4)
        self.assertIn("screen is 'menu'", problems)
        self.assertEqual(browser_checks.hook_problems(None), ['window.gameState is not exposed'])

    def test_missing_playwright_skips_everything(self):
        import builtins
        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name.startswith('playwright'):
                raise ImportError(name)
            return real_import(name, *args, **kwargs)

        builtins.__import__ = fake_import
        try:
            report = browser_checks.run_browser_checks('<html></html>', tempfile.gettempdir())
        finally:
            builtins.__import__ = real_import
        self.assertTrue(report.checks)
        self.assertTrue(all(c.status == SKIP for c in report.checks))
        self.assertIn('playwright install chromium', report.hint)

    def test_missing_playwright_capture_cover_gives_the_install_hint(self):
        import builtins
        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name.startswith('playwright'):
                raise ImportError(name)
            return real_import(name, *args, **kwargs)

        builtins.__import__ = fake_import
        try:
            path, problem = browser_checks.capture_cover('<html></html>', Path(tempfile.gettempdir()) / 'x.png')
        finally:
            builtins.__import__ = real_import
        self.assertIsNone(path)
        self.assertEqual(problem, browser_checks.INSTALL_HINT)
