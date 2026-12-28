"""Tests for the automatic evaluation of gallery results."""
import datetime
import io
import json
import os
import shutil
import tempfile
import tomllib
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from . import browser_checks, evaluation, judge, library
from .evaluation import FAIL, PASS, SKIP, CheckResult
from .tests import GAME_HTML, LibraryFixture
from .tests_runner import FAKE_CLAUDE, init_event, result_event, tool_event

GOOD_GAME = '''<!doctype html>
<html><body><canvas id="c"></canvas>
<script>
// Controls: arrows. No localStorage is used here.
/* fetch('https://example.com') would not work in the sandbox */
const ctx = new (window.AudioContext || window.webkitAudioContext)();
const ns = "http://www.w3.org/2000/svg";
</script></body></html>
'''


class StaticCheckTests(SimpleTestCase):
    def results(self, html):
        return {r.id: r for r in evaluation.static_checks(html)}

    def test_clean_game_passes_and_comments_are_ignored(self):
        r = self.results(GOOD_GAME)
        self.assertEqual({k: v.status for k, v in r.items()}, {
            'static.no_storage': PASS, 'static.no_external': PASS,
            'static.web_audio': PASS, 'static.canvas': PASS})
        self.assertIn('line 6', r['static.web_audio'].evidence)

    def test_storage_use_fails_with_its_line(self):
        r = self.results('<canvas></canvas>\n<script>\nlocalStorage.setItem("hi", 1);\n</script>')
        self.assertEqual(r['static.no_storage'].status, FAIL)
        self.assertEqual(r['static.no_storage'].evidence, 'line 3: localStorage.setItem("hi", 1);')
        for snippet in ('document.cookie = "a=1"', 'sessionStorage.x = 1', 'indexedDB.open("db")'):
            with self.subTest(snippet=snippet):
                self.assertEqual(self.results(f'<script>{snippet}</script>')['static.no_storage'].status, FAIL)

    def test_external_resources_fail(self):
        for snippet in ('<script src="https://cdn.example/x.js"></script>',
                        '<link href="//fonts.example/f.css" rel="stylesheet">',
                        '<style>@import url("x.css");</style>',
                        '<style>body{background:url(https://x/y.png)}</style>',
                        '<script>fetch("/scores")</script>',
                        '<script>new WebSocket("wss://x")</script>'):
            with self.subTest(snippet=snippet):
                self.assertEqual(self.results(snippet)['static.no_external'].status, FAIL)

    def test_missing_audio_and_canvas_fail(self):
        r = self.results('<div id="game"></div><script>document.body.append("x")</script>')
        self.assertEqual(r['static.web_audio'].status, FAIL)
        self.assertEqual(r['static.canvas'].status, FAIL)
        self.assertEqual(self.results('<script>document.createElement("canvas")</script>')['static.canvas'].status,
                         PASS)


class RuleMapTests(SimpleTestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def write(self, text):
        (self.dir / 'checks.toml').write_text(text)

    def test_missing_file_maps_nothing(self):
        self.assertEqual(evaluation.load_rule_map(self.dir, 20), {})

    def test_valid_map(self):
        self.write('[rules]\n"static.no_storage" = 2\n"play.pause" = 7\n')
        self.assertEqual(evaluation.load_rule_map(self.dir, 20), {'static.no_storage': 2, 'play.pause': 7})

    def test_bad_maps_are_rejected(self):
        for text in ('[rules]\n"static.nope" = 2\n', '[rules]\n"static.canvas" = 21\n',
                     '[rules]\n"static.canvas" = 0\n', '[rules]\n"static.canvas" = "4"\n',
                     '[rules]\n"static.canvas" = true\n', 'rules = 3\n', '[rules\n'):
            with self.subTest(text=text):
                self.write(text)
                with self.assertRaises(evaluation.EvaluationConfigError):
                    evaluation.load_rule_map(self.dir, 20)


def checks(**statuses):
    return {cid.replace('__', '.'): CheckResult(cid.replace('__', '.'), status, 'ev')
            for cid, status in statuses.items()}


class ShippedChecksTests(SimpleTestCase):
    def test_shipped_maps_load_within_each_games_rules(self):
        for slug in ('arkanoid', 'pacman', 'lunar-lander'):
            with self.subTest(game=slug):
                game = library.get_game(slug)
                mapping = evaluation.load_rule_map(game.path, game.rules_total)
                self.assertTrue(mapping)
                self.assertTrue(all(1 <= n <= game.rules_total for n in mapping.values()))
        pacman = library.get_game('pacman')
        self.assertEqual(evaluation.load_rule_map(pacman.path, pacman.rules_total)['play.hook_shape'], 25)
        lander = library.get_game('lunar-lander')
        mapping = evaluation.load_rule_map(lander.path, lander.rules_total)
        self.assertEqual((mapping['play.lander_autopilot'], mapping['play.lander_hook']), (22, 26))
        evaluation.check_play_tests(lander.path, lander.play_tests)


class MergeTests(SimpleTestCase):
    RULE_MAP = {'static.no_storage': 2, 'static.canvas': 4, 'play.pause': 7}

    def test_check_failure_beats_judge(self):
        verdicts = evaluation.merge(7, self.RULE_MAP, checks(static__no_storage=FAIL),
                                    judge={n: (True, 'looks fine') for n in range(1, 8)})
        self.assertEqual((verdicts[1].passed, verdicts[1].source), (False, 'static'))
        self.assertIn('static.no_storage: ev', verdicts[1].evidence)

    def test_conclusive_pass_settles_rule_but_weak_pass_defers_to_judge(self):
        verdicts = evaluation.merge(
            7, self.RULE_MAP, checks(static__no_storage=PASS, static__canvas=PASS, play__pause=PASS),
            judge={n: (False, f'judge says no to {n}') for n in range(1, 8)})
        self.assertEqual((verdicts[1].passed, verdicts[1].source), (True, 'static'))
        self.assertEqual((verdicts[3].passed, verdicts[3].source), (False, 'judge'))  # canvas present, not enough
        self.assertEqual((verdicts[6].passed, verdicts[6].source), (False, 'judge'))

    def test_skipped_check_defers_to_judge(self):
        verdicts = evaluation.merge(7, self.RULE_MAP, checks(play__pause=SKIP), judge={7: (True, 'pauses')})
        self.assertEqual((verdicts[6].passed, verdicts[6].source), (True, 'judge'))

    def test_without_judge_undecided_rules_are_unknown(self):
        verdicts = evaluation.merge(4, self.RULE_MAP, checks(static__no_storage=PASS, static__canvas=FAIL))
        self.assertEqual([v.passed for v in verdicts], [None, True, None, False])
        self.assertEqual(verdicts[0].source, 'none')

    def test_automatic_outcome(self):
        self.assertEqual(evaluation.automatic_outcome(checks(smoke__loads=FAIL, smoke__draws=PASS)), 'broken')
        self.assertEqual(evaluation.automatic_outcome(checks(smoke__loads=PASS, smoke__draws=FAIL)), 'broken')
        self.assertEqual(evaluation.automatic_outcome(checks(smoke__loads=PASS, smoke__draws=PASS)), 'first-try')
        self.assertIsNone(evaluation.automatic_outcome(checks(smoke__loads=SKIP)))
        self.assertIsNone(evaluation.automatic_outcome({}))


class EvaluationFileTests(SimpleTestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def test_round_trip_leaves_meta_untouched(self):
        meta = 'name = "Opus"\nrules_met = 18\nnote = "Mine."\n'
        (self.dir / 'meta.toml').write_text(meta)
        verdicts = [evaluation.RuleVerdict(1, True, 'judge', 'single "file"'),
                    evaluation.RuleVerdict(2, False, 'static', 'line 3: localStorage'),
                    evaluation.RuleVerdict(3, None, 'none', 'not decided')]
        ev = evaluation.Evaluation(prompt_version=1, rules_total=3, verdicts=verdicts, outcome='first-try',
                                   judge_model='claude-opus-5-5', judge_cost_usd=0.41,
                                   date=datetime.date(2026, 12, 5),
                                   checks=[CheckResult('static.no_storage', FAIL, 'line 3')])
        evaluation.write_evaluation(self.dir, ev)
        self.assertEqual((self.dir / 'meta.toml').read_text(), meta)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ['evaluation.toml', 'meta.toml'])
        data = tomllib.loads((self.dir / 'evaluation.toml').read_text())
        self.assertEqual((data['rules_met'], data['rules_total'], data['outcome']), (1, 3, 'first-try'))
        self.assertEqual([r['pass'] for r in data['rule']], [True, False, 'unknown'])
        self.assertEqual(data['rule'][0]['evidence'], 'single "file"')
        self.assertEqual(data['check'][0]['id'], 'static.no_storage')
        self.assertTrue(evaluation.is_evaluated(self.dir, 1))
        self.assertFalse(evaluation.is_evaluated(self.dir, 2))

    def test_metrics_are_written(self):
        ev = evaluation.Evaluation(prompt_version=1, rules_total=1,
                                   verdicts=[evaluation.RuleVerdict(1, True, 'play', 'ok')],
                                   metrics=[evaluation.Metric('autopilot', 'Autopilot', 7, 10)])
        evaluation.write_evaluation(self.dir, ev)
        data = tomllib.loads((self.dir / 'evaluation.toml').read_text())
        self.assertEqual(data['metric'], [{'id': 'autopilot', 'label': 'Autopilot', 'value': 7, 'total': 10}])
        self.assertEqual(data['rules_met'], 1)

    def test_failure_verdicts(self):
        verdicts = evaluation.failure_verdicts(3, 'output_limit', 'exceeded the 64000 output token maximum')
        self.assertEqual([v.passed for v in verdicts], [False, False, False])
        self.assertEqual({v.source for v in verdicts}, {'run'})
        self.assertIn('output_limit', verdicts[0].evidence)


def verdict_json(rules_total, failing=()):
    return json.dumps({'rules': [{'rule': n, 'pass': n not in failing, 'evidence': f'line {n}'}
                                 for n in range(1, rules_total + 1)]})


class ParseVerdictTests(SimpleTestCase):
    def test_valid_reply_with_text_around_it(self):
        text = 'Here is my verdict:\n```json\n' + verdict_json(3, failing=(2,)) + '\n```'
        self.assertEqual(judge.parse_verdicts(text, 3), {1: (True, 'line 1'), 2: (False, 'line 2'),
                                                         3: (True, 'line 3')})

    def test_unusable_replies(self):
        cases = {
            'no json': 'I think it is good.',
            'missing rule': verdict_json(2),
            'duplicate': json.dumps({'rules': [{'rule': 1, 'pass': True}, {'rule': 1, 'pass': True},
                                               {'rule': 2, 'pass': True}, {'rule': 3, 'pass': True}]}),
            'not a bool': json.dumps({'rules': [{'rule': n, 'pass': 'yes'} for n in (1, 2, 3)]}),
            'out of range': json.dumps({'rules': [{'rule': n, 'pass': True} for n in (1, 2, 3, 4)]}),
        }
        for name, text in cases.items():
            with self.subTest(case=name), self.assertRaises(judge.BadVerdict):
                judge.parse_verdicts(text, 3)


class JudgeFixture(LibraryFixture):
    """A fake claude for the judge, plus a temp folder standing in for the system one."""

    def setUp(self):
        super().setUp()
        self.bin = self.tmp / 'fake-claude'
        self.bin.write_text(FAKE_CLAUDE)
        self.bin.chmod(0o755)
        self.scenario = self.tmp / 'scenario.json'
        self.record = self.tmp / 'record.jsonl'
        self.logs = self.tmp / 'logs'
        self.runtmp = self.tmp / 'runtmp'
        self.runtmp.mkdir()
        for patcher in (mock.patch.dict(os.environ, {'FAKE_CLAUDE_SCENARIO': str(self.scenario),
                                                     'FAKE_CLAUDE_RECORD': str(self.record)}),
                        mock.patch.object(tempfile, 'tempdir', str(self.runtmp))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def judge_step(self, text, extra_events=()):
        return {'events': [init_event(tools=['Read']), tool_event('Read', file_path='prompt.md'),
                           *extra_events, result_event(model='claude-opus-5-5', text=text)]}

    def set_judge(self, step):
        self.scenario.write_text(json.dumps({'*': step}))

    def records(self):
        if not self.record.exists():
            return []
        return [json.loads(line) for line in self.record.read_text().splitlines()]


class RunJudgeTests(JudgeFixture):
    def run_judge(self, screenshots=()):
        return judge.run_judge(
            prompt='Blocks.\n', html=GAME_HTML, screenshots=list(screenshots),
            checks=[CheckResult('static.no_storage', PASS, 'not found')], rule_map={'static.no_storage': 2},
            rules_total=3, log_path=self.logs / 'judge.jsonl', repo_root=self.tmp / 'elsewhere',
            executable=str(self.bin))

    def test_valid_reply(self):
        shot = self.tmp / '01-start.png'
        shot.write_bytes(b'png')
        self.set_judge(self.judge_step(verdict_json(3, failing=(3,))))
        outcome = self.run_judge([shot])
        self.assertEqual(outcome.error, '')
        self.assertEqual(outcome.verdicts[3], (False, 'line 3'))
        self.assertEqual(outcome.stats['cost_usd'], 0.42)
        call = self.records()[0]
        # Read-only, its own folder with only the inputs, nothing naming the model that wrote the game.
        self.assertEqual(call['argv'][call['argv'].index('--tools') + 1], 'Read')
        self.assertEqual(call['argv'][call['argv'].index('--model') + 1], 'claude-opus-5-5')
        self.assertEqual(call['cwd_files'], ['checks.json', 'index.html', 'prompt.md', 'screenshots'])
        self.assertIn('rules 1 to 3', call['stdin'])
        self.assertIn('01-start.png', call['stdin'])
        self.assertEqual(list(self.runtmp.iterdir()), [])

    def test_missing_rule_is_an_error(self):
        self.set_judge(self.judge_step(verdict_json(2)))
        outcome = self.run_judge()
        self.assertIsNone(outcome.verdicts)
        self.assertIn('rules missing from the reply: 3', outcome.error)

    def test_non_json_reply_is_an_error(self):
        self.set_judge(self.judge_step('Looks great to me!'))
        self.assertIn('no JSON object', self.run_judge().error)

    def test_read_outside_the_folder_is_contaminated(self):
        self.set_judge(self.judge_step(verdict_json(3), extra_events=[
            tool_event('Read', file_path=str(self.root / 'arkanoid' / 'anthropic' / 'opus-5.5' / 'meta.toml'))]))
        outcome = self.run_judge()
        self.assertIsNone(outcome.verdicts)
        self.assertIn('contaminated', outcome.error)
        self.assertEqual(len(list(self.runtmp.iterdir())), 1)  # kept for inspection

    def test_write_is_contaminated(self):
        self.set_judge(self.judge_step(verdict_json(3), extra_events=[
            tool_event('Write', file_path='verdict.json')]))
        self.assertIn('used tool Write', self.run_judge().error)


PNG_BYTES = b'\x89PNG\r\n\x1a\n' + b'fake picture'


def fake_report_with_cover(html, screenshots_dir, **kwargs):
    report = fake_browser_report()
    report.cover_shot = Path(screenshots_dir) / browser_checks.COVER_FILE
    report.cover_shot.write_bytes(PNG_BYTES)
    return report


def fake_capture(html, path):
    Path(path).write_bytes(PNG_BYTES)
    return Path(path), ''


def fake_browser_report(*args, **kwargs):
    return browser_checks.BrowserReport(checks=[
        CheckResult('smoke.loads', PASS, 'no errors'), CheckResult('smoke.draws', PASS, '3+ colours'),
        CheckResult('smoke.reacts', PASS, 'changed')])


class EvaluateCommandFixture(JudgeFixture):
    def setUp(self):
        super().setUp()
        self.ok = self.add_result('tetris', 'anthropic', 'model-a',
                                  meta='name = "A"\nprompt_version = 1\nrules_met = 9\n',
                                  html='<canvas></canvas><script>localStorage.x = 1</script>')
        self.broken = self.add_result('tetris', 'anthropic', 'model-b', html=None, meta=(
            'name = "B"\nprompt_version = 1\noutcome = "broken"\nfailure = "output_limit"\n'
            'failure_detail = "exceeded the 64000 output token maximum"\n'))
        (self.root / 'tetris' / 'checks.toml').write_text('[rules]\n"static.no_storage" = 2\n')
        browser = mock.patch.object(browser_checks, 'run_browser_checks', side_effect=fake_browser_report)
        browser.start()
        self.addCleanup(browser.stop)
        ready = mock.patch.object(browser_checks, 'ensure_browser', return_value=None)
        self.ensure_browser = ready.start()
        self.addCleanup(ready.stop)

    def call(self, *args, expect_error=False):
        out = io.StringIO()
        argv = ['evaluate_game_results', 'tetris', '--claude-bin', str(self.bin), '--logs-dir', str(self.logs),
                *args]
        if expect_error:
            with self.assertRaises(CommandError) as ctx:
                call_command(*argv, stdout=out)
            return out.getvalue(), str(ctx.exception)
        call_command(*argv, stdout=out)
        return out.getvalue(), None

    def evaluation(self, folder):
        return tomllib.loads((folder / 'evaluation.toml').read_text())


class EvaluateCommandTests(EvaluateCommandFixture):
    def test_evaluates_results_and_never_touches_meta(self):
        meta_before = (self.ok / 'meta.toml').read_text()
        self.set_judge(self.judge_step(verdict_json(10, failing=(7,))))
        out, _ = self.call()
        self.assertEqual((self.ok / 'meta.toml').read_text(), meta_before)
        ev = self.evaluation(self.ok)
        rules = {r['number']: r for r in ev['rule']}
        self.assertEqual((rules[2]['pass'], rules[2]['source']), (False, 'static'))  # check beats the judge
        self.assertEqual((rules[7]['pass'], rules[7]['source']), (False, 'judge'))
        self.assertEqual((ev['rules_met'], ev['outcome'], ev['judge_model']), (8, 'first-try', 'claude-opus-5-5'))
        self.assertEqual(ev['judge_runner_version'], '9.9.9 (Claude Code)')
        self.assertIn('8/10 rules', out)
        self.assertIn('judge $0.42', out)
        # The failure record was scored without a judge run.
        broken = self.evaluation(self.broken)
        self.assertEqual((broken['rules_met'], broken['outcome']), (0, 'broken'))
        self.assertNotIn('judge_model', broken)
        self.assertEqual(len(self.records()), 1)
        # The gallery shows the manual 9 for A and the automatic 0 for B.
        game = library.get_game('tetris')
        self.assertEqual(game.result('anthropic', 'model-a').rules_met, 9)
        self.assertTrue(game.result('anthropic', 'model-b').rules_met_is_auto)

    def test_already_evaluated_results_are_skipped(self):
        self.set_judge(self.judge_step(verdict_json(10)))
        self.call()
        out, _ = self.call()
        self.assertEqual(out.count('already evaluated'), 2)
        self.assertEqual(len(self.records()), 1)
        self.call('--only', 'anthropic/model-a', '--force')
        self.assertEqual(len(self.records()), 2)

    def test_no_judge(self):
        out, _ = self.call('--no-judge', '--only', 'anthropic/model-a')
        ev = self.evaluation(self.ok)
        self.assertEqual(ev['rules_met'], 0)
        self.assertEqual(sum(1 for r in ev['rule'] if r['pass'] == 'unknown'), 9)
        self.assertIn('(9 unknown)', out)
        self.assertEqual(self.records(), [])

    def test_judge_failure_writes_nothing_and_goes_on(self):
        self.add_result('tetris', 'anthropic', 'model-c', meta='name = "C"\nprompt_version = 1\n')
        self.set_judge(self.judge_step('No JSON here.'))
        out, err = self.call(expect_error=True)
        self.assertIn('judge reply unusable', out)
        self.assertFalse((self.ok / 'evaluation.toml').exists())
        self.assertFalse((self.ok.parent / 'model-c' / 'evaluation.toml').exists())
        self.assertTrue((self.broken / 'evaluation.toml').exists())
        self.assertIn('2 result(s) could not be evaluated', err)

    def test_older_prompt_results_and_bad_arguments(self):
        self.add_result('tetris', 'anthropic', 'old', meta='name = "Old"\nprompt_version = 0\n')
        self.set_judge(self.judge_step(verdict_json(10)))
        out, _ = self.call('--only', 'anthropic/old')
        self.assertIn('made with prompt v0', out)
        self.assertIn('no result anthropic/nope', self.call('--only', 'anthropic/nope', expect_error=True)[1])
        for game in ('pong', '..'):
            with self.subTest(game=game), self.assertRaises(CommandError):
                call_command('evaluate_game_results', game, stdout=io.StringIO())
        (self.root / 'tetris' / 'checks.toml').write_text('[rules]\n"static.nope" = 2\n')
        self.assertIn('unknown check', self.call(expect_error=True)[1])


class PlayTestsCommandTests(EvaluateCommandFixture):
    """play_tests in game.toml picks the suite, and the suite's metrics are written."""

    def set_play_tests(self, name):
        info = self.root / 'tetris' / 'game.toml'
        info.write_text(info.read_text() + f'play_tests = "{name}"\n')

    def test_unknown_suite_stops_with_the_file(self):
        self.set_play_tests('tetris')
        _, err = self.call('--no-judge', expect_error=True)
        self.assertIn('game.toml: unknown play_tests "tetris"', err)
        self.assertFalse((self.ok / 'evaluation.toml').exists())

    def test_default_suite_is_gamestate(self):
        self.call('--no-judge', '--only', 'anthropic/model-a')
        self.assertEqual(browser_checks.run_browser_checks.call_args.kwargs['play_tests'], 'gamestate')

    def test_suite_and_metrics_reach_evaluation_toml(self):
        self.set_play_tests('lander')

        def report(*args, **kwargs):
            r = fake_browser_report()
            r.metrics.append(evaluation.Metric('autopilot', 'Autopilot', 7, 10))
            return r

        browser_checks.run_browser_checks.side_effect = report
        self.call('--no-judge', '--only', 'anthropic/model-a')
        self.assertEqual(browser_checks.run_browser_checks.call_args.kwargs['play_tests'], 'lander')
        self.assertEqual(self.evaluation(self.ok)['metric'][0]['value'], 7)
        result = library.get_game('tetris').result('anthropic', 'model-a')
        # A metric is a measurement, so it shows even without the judge (rules_met does not).
        self.assertEqual([(m.label, m.value, m.total) for m in result.metrics], [('Autopilot', 7, 10)])


class BrowserSetupCommandTests(EvaluateCommandFixture):
    """The browser is checked (and installed) first; without it nothing is evaluated."""

    def test_browser_is_checked_before_anything_runs(self):
        self.set_judge(self.judge_step(verdict_json(10)))
        self.call('--only', 'anthropic/model-a')
        self.ensure_browser.assert_called_once()
        self.assertTrue((self.ok / 'evaluation.toml').exists())

    def test_missing_browser_stops_before_the_judge(self):
        self.ensure_browser.return_value = 'the browser cannot start (boom); install the browser checks once'
        self.set_judge(self.judge_step(verdict_json(10)))
        _, err = self.call(expect_error=True)
        self.assertIn('the browser cannot start (boom)', err)
        self.assertIn('--no-browser', err)
        self.assertFalse((self.ok / 'evaluation.toml').exists())
        self.assertFalse((self.broken / 'evaluation.toml').exists())
        self.assertEqual(self.records(), [])
        browser_checks.run_browser_checks.assert_not_called()

    def test_no_browser_evaluates_as_before(self):
        self.ensure_browser.return_value = 'the browser cannot start'
        self.call('--no-browser', '--no-judge', '--only', 'anthropic/model-a')
        self.ensure_browser.assert_not_called()
        browser_checks.run_browser_checks.assert_not_called()
        checks = {c['id']: c['status'] for c in self.evaluation(self.ok)['check']}
        self.assertEqual(checks['smoke.loads'], 'skip')
        self.assertEqual(checks['play.hook_shape'], 'skip')
        self.assertFalse((self.ok / 'screenshot.png').exists())

    def test_only_failure_records_need_no_browser(self):
        self.ensure_browser.return_value = 'the browser cannot start'
        self.call('--only', 'anthropic/model-b')
        self.ensure_browser.assert_not_called()

    def test_screenshots_only_refuses_no_browser(self):
        _, err = self.call('--screenshots-only', '--no-browser', expect_error=True)
        self.assertIn('needs the browser', err)


class EnsureBrowserTests(SimpleTestCase):
    def setUp(self):
        installed = mock.patch.object(browser_checks, '_playwright_installed', return_value=True)
        installed.start()
        self.addCleanup(installed.stop)

    def test_missing_playwright_gives_the_hint(self):
        with mock.patch.object(browser_checks, '_playwright_installed', return_value=False), \
                mock.patch.object(browser_checks, '_launch_problem') as launch:
            self.assertIn('Playwright is not installed', browser_checks.ensure_browser())
        launch.assert_not_called()

    def test_ready_browser_installs_nothing(self):
        with mock.patch.object(browser_checks, '_launch_problem', return_value=None), \
                mock.patch.object(browser_checks, '_install_chromium') as install:
            self.assertIsNone(browser_checks.ensure_browser())
        install.assert_not_called()

    def test_missing_chromium_is_installed_once(self):
        missing = "BrowserType.launch: Executable doesn't exist at /x/chrome"
        announced = []
        with mock.patch.object(browser_checks, '_launch_problem', side_effect=[missing, None]), \
                mock.patch.object(browser_checks, '_install_chromium', return_value=True) as install:
            self.assertIsNone(browser_checks.ensure_browser(on_install=lambda: announced.append(1)))
        install.assert_called_once()
        self.assertEqual(announced, [1])

    def test_failed_install_gives_the_hint(self):
        missing = "BrowserType.launch: Executable doesn't exist at /x/chrome"
        with mock.patch.object(browser_checks, '_launch_problem', return_value=missing), \
                mock.patch.object(browser_checks, '_install_chromium', return_value=False):
            problem = browser_checks.ensure_browser()
        self.assertIn("Executable doesn't exist", problem)
        self.assertIn('playwright install chromium', problem)

    def test_other_launch_errors_are_not_installed_over(self):
        with mock.patch.object(browser_checks, '_launch_problem', return_value='missing libnss3'), \
                mock.patch.object(browser_checks, '_install_chromium') as install:
            self.assertIn('missing libnss3', browser_checks.ensure_browser())
        install.assert_not_called()


class ScreenshotTests(EvaluateCommandFixture):
    """screenshot.png from a full evaluation, and from --screenshots-only."""

    def use_browser(self, side_effect):
        patcher = mock.patch.object(browser_checks, 'run_browser_checks', side_effect=side_effect)
        patcher.start()
        self.addCleanup(patcher.stop)

    def use_capture(self, side_effect):
        patcher = mock.patch.object(browser_checks, 'capture_cover', side_effect=side_effect)
        capture = patcher.start()
        self.addCleanup(patcher.stop)
        return capture

    def test_evaluation_saves_the_screenshot_even_when_the_judge_fails(self):
        self.use_browser(fake_report_with_cover)
        self.set_judge(self.judge_step('No JSON here.'))
        self.call('--only', 'anthropic/model-a', expect_error=True)
        self.assertEqual((self.ok / 'screenshot.png').read_bytes(), PNG_BYTES)
        self.assertFalse((self.ok / 'evaluation.toml').exists())

    def test_evaluation_never_touches_a_hand_made_cover(self):
        self.use_browser(fake_report_with_cover)
        (self.ok / 'cover.png').write_bytes(b'mine')
        (self.ok / 'screenshot.png').write_bytes(b'old')
        self.set_judge(self.judge_step(verdict_json(10)))
        self.call('--only', 'anthropic/model-a', '--force')
        self.assertEqual((self.ok / 'cover.png').read_bytes(), b'mine')
        self.assertEqual((self.ok / 'screenshot.png').read_bytes(), PNG_BYTES)

    def test_skipped_browser_keeps_the_old_screenshot(self):
        (self.ok / 'screenshot.png').write_bytes(b'old')  # fake_browser_report takes no picture
        self.set_judge(self.judge_step(verdict_json(10)))
        self.call('--only', 'anthropic/model-a')
        self.assertEqual((self.ok / 'screenshot.png').read_bytes(), b'old')

    def test_screenshot_never_writes_through_a_symlink(self):
        self.use_browser(fake_report_with_cover)
        outside = self.tmp / 'outside.png'
        outside.write_bytes(b'outside')
        (self.ok / 'screenshot.png').symlink_to(outside)
        self.call('--only', 'anthropic/model-a', '--no-judge')
        self.assertEqual(outside.read_bytes(), b'outside')
        self.assertFalse((self.ok / 'screenshot.png').is_symlink())

    def test_screenshots_only_backfills_without_evaluating(self):
        capture = self.use_capture(fake_capture)
        old = self.add_result('tetris', 'anthropic', 'old', meta='name = "Old"\nprompt_version = 0\n')
        (self.ok / 'evaluation.toml').write_text('rules_met = 3\n')
        out, _ = self.call('--screenshots-only')
        self.assertEqual((self.ok / 'screenshot.png').read_bytes(), PNG_BYTES)
        self.assertEqual((old / 'screenshot.png').read_bytes(), PNG_BYTES)  # older prompts too
        self.assertEqual((self.ok / 'evaluation.toml').read_text(), 'rules_met = 3\n')
        self.assertFalse((old / 'evaluation.toml').exists())
        self.assertFalse((self.broken / 'screenshot.png').exists())
        self.assertIn('no game file (failed run)', out)
        self.assertEqual(capture.call_count, 2)
        self.assertEqual(self.records(), [])  # no judge

    def test_screenshots_only_skips_existing_unless_forced(self):
        capture = self.use_capture(fake_capture)
        (self.ok / 'screenshot.png').write_bytes(b'old')
        out, _ = self.call('--screenshots-only', '--only', 'anthropic/model-a')
        self.assertIn('already has a screenshot', out)
        self.assertEqual((self.ok / 'screenshot.png').read_bytes(), b'old')
        self.call('--screenshots-only', '--only', 'anthropic/model-a', '--force')
        self.assertEqual((self.ok / 'screenshot.png').read_bytes(), PNG_BYTES)
        self.assertEqual(capture.call_count, 1)

    def test_screenshots_only_without_a_browser(self):
        self.use_capture(lambda html, path: (None, browser_checks.INSTALL_HINT))
        _, err = self.call('--screenshots-only', expect_error=True)
        self.assertIn('playwright install chromium', err)
        self.assertFalse((self.ok / 'screenshot.png').exists())
