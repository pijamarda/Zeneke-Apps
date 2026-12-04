"""Tests for the run_game_models command. A fake claude script stands in for the CLI."""
import datetime
import io
import json
import os
import shutil
import sys
import tempfile
import textwrap
import tomllib
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

from . import library, runner
from .tests import GAME_HTML, LibraryFixture

# A stand-in for the claude CLI. Behaviour comes from the JSON file named by
# $FAKE_CLAUDE_SCENARIO; what it received is appended to $FAKE_CLAUDE_RECORD.
FAKE_CLAUDE = textwrap.dedent('''\
    #!PYTHON
    import json, os, sys, time
    if sys.argv[1:] == ['--version']:
        print('9.9.9 (Claude Code)')
        sys.exit(0)
    scenario = json.load(open(os.environ['FAKE_CLAUDE_SCENARIO']))
    stdin = sys.stdin.read()
    with open(os.environ['FAKE_CLAUDE_RECORD'], 'a') as fh:
        fh.write(json.dumps({
            'argv': sys.argv[1:], 'cwd': os.getcwd(), 'stdin': stdin,
            'env': {k: v for k, v in os.environ.items() if k.startswith('CLAUDE_CODE_')},
            'cwd_files': sorted(os.listdir('.')),
        }) + '\\n')
    model = sys.argv[sys.argv.index('--model') + 1]
    step = scenario.get(model, scenario.get('*', {}))
    if step.get('sleep'):
        time.sleep(step['sleep'])
    for name, body in step.get('files', {}).items():
        os.makedirs(os.path.dirname(name) or '.', exist_ok=True)
        open(name, 'w').write(body)
    for event in step.get('events', []):
        print(json.dumps(event))
    sys.stderr.write(step.get('stderr', ''))
    sys.exit(step.get('exit', 0))
''').replace('PYTHON', sys.executable)


def init_event(tools=runner.ALLOWED_TOOLS, mcp_servers=(), model='claude-x'):
    return {'type': 'system', 'subtype': 'init', 'tools': list(tools),
            'mcp_servers': list(mcp_servers), 'model': model}


def tool_event(name, **tool_input):
    return {'type': 'assistant', 'message': {'content': [
        {'type': 'tool_use', 'id': 't1', 'name': name, 'input': tool_input}]}}


def result_event(model='claude-x', is_error=False, text='Done.', output_tokens=1234):
    return {'type': 'result', 'subtype': 'error' if is_error else 'success', 'is_error': is_error,
            'duration_api_ms': 117400, 'num_turns': 3, 'result': text, 'total_cost_usd': 0.42,
            'usage': {'output_tokens': output_tokens},
            'modelUsage': {model: {'outputTokens': output_tokens},
                           'claude-haiku-5-5': {'outputTokens': 10}}}


OUTPUT_LIMIT_TEXT = ("API Error: Claude's response exceeded the 64000 output token maximum. "
                     'To configure this behavior, set the CLAUDE_CODE_MAX_OUTPUT_TOKENS environment variable.')


def clean_step(model='claude-x', html=GAME_HTML):
    return {'files': {'index.html': html}, 'events': [
        init_event(model=model),
        tool_event('Write', file_path='index.html', content=html),
        result_event(model=model),
    ]}


RUNS_TOML = '''
[defaults]
runner = "claude"
vendor = "anthropic"
timeout_minutes = 1

[[run]]
model = "claude-a"
slug = "model-a"
name = "Model A"
batch = "b1"

[[run]]
model = "claude-b"
slug = "model-b"
name = "Model B"
batch = "b1"

[[run]]
model = "claude-c"
slug = "model-c"
batch = "b2"
'''


class ConfigTests(SimpleTestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def load(self, text):
        (self.dir / 'runs.toml').write_text(text)
        return runner.load_runs(self.dir)

    def assertConfigError(self, text, fragment):
        with self.assertRaises(runner.ConfigError) as ctx:
            self.load(text)
        self.assertIn(fragment, str(ctx.exception))

    def test_run_inherits_defaults(self):
        runs = self.load(RUNS_TOML)
        self.assertEqual([r.label for r in runs], ['anthropic/model-a', 'anthropic/model-b', 'anthropic/model-c'])
        self.assertEqual(runs[0].runner, 'claude')
        self.assertEqual(runs[0].timeout_minutes, 1)
        self.assertEqual(runs[0].max_output_tokens, runner.DEFAULT_MAX_OUTPUT_TOKENS)
        self.assertEqual(runs[2].name, 'model-c')  # falls back to the slug
        self.assertEqual(runs[0].result_dir(self.dir), self.dir / 'anthropic' / 'model-a')

    def test_run_overrides_defaults(self):
        runs = self.load('[defaults]\nvendor = "anthropic"\n[[run]]\nmodel = "m"\nslug = "s"\nvendor = "openai"\n')
        self.assertEqual(runs[0].vendor, 'openai')

    def test_invalid_configs(self):
        cases = [
            ('[[run]\nmodel = ', 'cannot be read'),
            ('[defaults]\nvendor = "anthropic"\n', 'no [[run]]'),
            ('[[run]]\nslug = "s"\nvendor = "v"\n', 'missing "model"'),
            ('[[run]]\nmodel = "m"\nvendor = "v"\n', 'missing "slug"'),
            ('[[run]]\nmodel = "m"\nslug = "s"\n', 'missing "vendor"'),
            ('[[run]]\nmodel = "m"\nslug = "Opus 5"\nvendor = "v"\n', '"slug" must use'),
            ('[[run]]\nmodel = "m"\nslug = "../x"\nvendor = "v"\n', '"slug" must use'),
            ('[[run]]\nmodel = "m"\nslug = "s"\nvendor = ".hidden"\n', '"vendor" must use'),
            ('[[run]]\nmodel = "m"\nslug = "s"\nvendor = "v"\n[[run]]\nmodel = "n"\nslug = "s"\nvendor = "v"\n',
             'another run already saves to v/s'),
            ('[[run]]\nmodel = "m"\nslug = "s"\nvendor = "v"\nrunner = "opencode"\n', 'unsupported runner'),
            ('[[run]]\nmodel = "m"\nslug = "s"\nvendor = "v"\ntimeout_minutes = -1\n', 'positive number'),
            ('[[run]]\nmodel = "m"\nslug = "s"\nvendor = "v"\ncolour = "red"\n', 'unknown field'),
        ]
        for text, fragment in cases:
            with self.subTest(fragment=fragment):
                self.assertConfigError(text, fragment)

    def test_missing_file(self):
        with self.assertRaises(runner.ConfigError):
            runner.load_runs(self.dir)

    def test_select_by_batch_and_only(self):
        runs = self.load(RUNS_TOML)
        self.assertEqual([r.slug for r in runner.select_runs(runs, batch='b1')], ['model-a', 'model-b'])
        self.assertEqual([r.slug for r in runner.select_runs(runs, only=['model-c', 'model-a'])],
                         ['model-a', 'model-c'])
        self.assertEqual([r.slug for r in runner.select_runs(runs, batch='b1', only=['model-c'])], [])
        with self.assertRaises(runner.ConfigError):
            runner.select_runs(runs, only=['nope'])

    def test_shipped_arkanoid_runs_load(self):
        game_dir = Path(settings.BASE_DIR) / 'games' / 'library' / 'arkanoid'
        runs = runner.load_runs(game_dir)
        self.assertTrue(runs)
        self.assertTrue(all(r.runner == 'claude' and r.vendor == 'anthropic' for r in runs))

    def test_shipped_pacman_runs_batches(self):
        game_dir = Path(settings.BASE_DIR) / 'games' / 'library' / 'pacman'
        runs = runner.load_runs(game_dir)
        self.assertTrue(all(r.runner == 'claude' and r.vendor == 'anthropic' for r in runs))
        for batch in ('b1', 'b2', 'b3', 'b4'):
            models = [r.model for r in runner.select_runs(runs, batch=batch)]
            self.assertTrue(models, batch)
            self.assertFalse([m for m in models if m.startswith('claude-fable')], batch)
        self.assertEqual([r.model for r in runner.select_runs(runs, batch='b3')],
                         ['claude-opus-4-8', 'claude-opus-4-7', 'claude-opus-4-6'])
        fable = [r.model for r in runs if r.model.startswith('claude-fable')]
        self.assertTrue(fable)
        self.assertTrue(all(r.batch == 'fable' for r in runs if r.model.startswith('claude-fable')))


class ClaudeCommandTests(SimpleTestCase):
    def test_command_line_and_env(self):
        run = runner.RunSpec(model='claude-sonnet-5-5', slug='sonnet-5.5', vendor='anthropic',
                             max_output_tokens=50000)
        argv, env = runner.claude_command(run, '/bin/claude')
        self.assertEqual(argv[:4], ['/bin/claude', '-p', '--model', 'claude-sonnet-5-5'])
        self.assertIn('--restricted', argv)
        self.assertEqual(argv[argv.index('--tools') + 1], 'Read,Write,Edit')
        self.assertEqual(argv[argv.index('--permission-mode') + 1], 'dontAsk')
        self.assertIn('Write(./**)', argv)
        self.assertNotIn('--fallback-model', argv)
        self.assertEqual(env['CLAUDE_CODE_MAX_OUTPUT_TOKENS'], '50000')
        self.assertEqual(env['CLAUDE_CODE_DISABLE_CLAUDE_MDS'], '1')
        self.assertEqual(env['CLAUDE_CODE_DISABLE_ARTIFACT'], '1')
        self.assertNotIn('HOME', env)


class LogParsingTests(SimpleTestCase):
    def lines(self, *events):
        return [json.dumps(e) for e in events] + ['not json', '']

    def test_success(self):
        log = runner.parse_claude_log(self.lines(
            init_event(), tool_event('Write', file_path='index.html'),
            result_event(model='claude-sonnet-5-5')))
        self.assertFalse(log.is_error)
        self.assertEqual([c.name for c in log.tool_calls], ['Write'])
        self.assertEqual(log.final_text, 'Done.')
        self.assertEqual(log.stats(), {'api_seconds': 117, 'output_tokens': 1234, 'turns': 3,
                                       'cost_usd': 0.42, 'served_model': 'claude-sonnet-5-5'})

    def test_error_result(self):
        log = runner.parse_claude_log(self.lines(init_event(), result_event(is_error=True, text='limit')))
        self.assertTrue(log.is_error)
        self.assertEqual(log.error_text, 'limit')

    def test_missing_result(self):
        log = runner.parse_claude_log(self.lines(init_event()))
        self.assertTrue(log.is_error)
        self.assertIn('without a result', log.error_text)
        self.assertEqual(log.stats()['served_model'], 'claude-x')


class ClassifyFailureTests(SimpleTestCase):
    def test_model_failures(self):
        self.assertEqual(runner.classify_failure(error_text=OUTPUT_LIMIT_TEXT), runner.OUTPUT_LIMIT)
        self.assertEqual(runner.classify_failure(timed_out=True), runner.TIMEOUT)
        self.assertEqual(runner.classify_failure(no_game=True), runner.NO_HTML)

    def test_everything_else_is_infrastructure(self):
        for text in ('Usage limit reached', 'Invalid API key · Please run /login',
                     'authentication_error', 'model: claude-nope not found', 'something new', ''):
            with self.subTest(text=text):
                self.assertIsNone(runner.classify_failure(error_text=text))


class AuditTests(SimpleTestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        self.workdir = self.base / 'run'
        self.workdir.mkdir()
        (self.base / 'secret.html').write_text('x')

    def audit(self, *calls, init=None):
        log = runner.parse_claude_log(json.dumps(e) for e in [init or init_event(), *calls])
        return runner.audit(log, self.workdir)

    def test_clean(self):
        self.assertEqual(self.audit(
            tool_event('Write', file_path='index.html'),
            tool_event('Read', file_path=str(self.workdir / 'index.html')),
            tool_event('Edit', file_path='./sub/../index.html'),
        ), [])

    def test_absolute_outside_path(self):
        problems = self.audit(tool_event('Read', file_path=str(self.base / 'secret.html')))
        self.assertEqual(len(problems), 1)
        self.assertIn('outside its folder', problems[0])

    def test_dotdot_path(self):
        self.assertTrue(self.audit(tool_event('Read', file_path='../secret.html')))

    def test_home_path(self):
        self.assertTrue(self.audit(tool_event('Read', file_path='~/.claude/CLAUDE.md')))

    def test_symlink_escape(self):
        (self.workdir / 'link').symlink_to(self.base)
        self.assertTrue(self.audit(tool_event('Read', file_path='link/secret.html')))

    def test_refused_read_still_counts(self):
        refused = {'type': 'user', 'message': {'content': [
            {'type': 'tool_result', 'tool_use_id': 't1', 'is_error': True, 'content': 'denied'}]}}
        self.assertTrue(self.audit(tool_event('Read', file_path='/etc/passwd'), refused))

    def test_other_tool(self):
        self.assertEqual(self.audit(tool_event('Bash', command='ls ..')), ['used tool Bash'])

    def test_unexpected_tools_or_mcp_loaded(self):
        problems = self.audit(init=init_event(tools=['Read', 'Write', 'Edit', 'Bash'],
                                              mcp_servers=[{'name': 'github', 'status': 'connected'}]))
        self.assertEqual(len(problems), 2)

    def test_missing_init(self):
        log = runner.parse_claude_log(json.dumps(e) for e in [tool_event('Write', file_path='index.html')])
        self.assertTrue(runner.audit(log, self.workdir))
        self.assertEqual(runner.audit(runner.parse_claude_log([]), self.workdir), [])

    def test_read_only_audit_rejects_writes(self):
        log = runner.parse_claude_log(json.dumps(e) for e in [
            init_event(tools=['Read']), tool_event('Write', file_path='index.html')])
        self.assertEqual(runner.audit(log, self.workdir, allowed_tools=('Read',)), ['used tool Write'])
        loaded_write = runner.parse_claude_log(json.dumps(e) for e in [init_event()])
        self.assertIn('extra tools were loaded: Edit, Write',
                      runner.audit(loaded_write, self.workdir, allowed_tools=('Read',)))

    def test_workdir_inside_repo_refused(self):
        with self.assertRaises(runner.ConfigError):
            runner.check_workdir(self.workdir, self.base)
        runner.check_workdir(self.workdir, self.base / 'elsewhere')


class PickAndWriteTests(SimpleTestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def test_file_wins_and_extra_files_listed(self):
        (self.dir / 'index.html').write_text(GAME_HTML)
        (self.dir / 'notes.md').write_text('x')
        html, delivery, extra = runner.pick_game(self.dir, '<html></html>')
        self.assertEqual((html.decode(), delivery, extra), (GAME_HTML, 'file', ['notes.md']))

    def test_single_document_in_reply(self):
        reply = 'Here it is:\n```html\n<!DOCTYPE html>\n<html><body>hi</body></html>\n```\nEnjoy.'
        html, delivery, _ = runner.pick_game(self.dir, reply)
        self.assertEqual(delivery, 'reply')
        self.assertEqual(html.decode(), '<!DOCTYPE html>\n<html><body>hi</body></html>\n')

    def test_no_game(self):
        for reply in ('No game.', '<html>a</html> and <html>b</html>'):
            with self.subTest(reply=reply), self.assertRaises(runner.NoGame):
                runner.pick_game(self.dir, reply)

    def test_meta_parses_and_skips_none(self):
        text = runner.format_meta({'name': 'Sonnet "5.5"', 'date': datetime.date(2026, 12, 3),
                                   'prompt_version': 1, 'cost_usd': 0.42, 'served_model': None,
                                   'extra_files': ['a.js']})
        data = tomllib.loads(text)
        self.assertEqual(data, {'name': 'Sonnet "5.5"', 'date': datetime.date(2026, 12, 3),
                                'prompt_version': 1, 'cost_usd': 0.42, 'extra_files': ['a.js']})

    def test_write_result_creates_folders(self):
        target = self.dir / 'anthropic' / 'm'
        runner.write_result(target, b'<html></html>', 'name = "M"\n')
        self.assertEqual(sorted(p.name for p in target.iterdir()), ['index.html', 'meta.toml'])


class CommandTests(LibraryFixture):
    def setUp(self):
        super().setUp()
        self.game_dir = self.root / 'tetris'
        (self.game_dir / 'runs.toml').write_text(RUNS_TOML)
        self.bin = self.tmp / 'fake-claude'
        self.bin.write_text(FAKE_CLAUDE)
        self.bin.chmod(0o755)
        self.scenario = self.tmp / 'scenario.json'
        self.record = self.tmp / 'record.jsonl'
        self.logs = self.tmp / 'logs'
        self.runtmp = self.tmp / 'runtmp'  # stands in for the system temp folder
        self.runtmp.mkdir()
        env = mock.patch.dict(os.environ, {'FAKE_CLAUDE_SCENARIO': str(self.scenario),
                                           'FAKE_CLAUDE_RECORD': str(self.record)})
        env.start()
        self.addCleanup(env.stop)
        tmp = mock.patch.object(tempfile, 'tempdir', str(self.runtmp))
        tmp.start()
        self.addCleanup(tmp.stop)

    def set_scenario(self, **steps):
        self.scenario.write_text(json.dumps({k.replace('_', '-'): v for k, v in steps.items()}))

    def call(self, *args, expect_error=False):
        out = io.StringIO()
        argv = ['run_game_models', 'tetris', '--claude-bin', str(self.bin), '--logs-dir', str(self.logs), *args]
        if expect_error:
            with self.assertRaises(CommandError) as ctx:
                call_command(*argv, stdout=out)
            return out.getvalue(), str(ctx.exception)
        call_command(*argv, stdout=out)
        return out.getvalue(), None

    def records(self):
        if not self.record.exists():
            return []
        return [json.loads(line) for line in self.record.read_text().splitlines()]

    def test_list_runs_nothing(self):
        self.set_scenario(**{'*': clean_step()})
        out, _ = self.call('--list')
        self.assertIn('anthropic/model-a', out)
        self.assertIn('to run', out)
        self.assertEqual(self.records(), [])

    def test_saves_results_in_library_layout(self):
        self.set_scenario(**{'*': clean_step(model='claude-a')})
        out, _ = self.call('--batch', 'b1')
        self.assertIn('saved', out)
        result_dir = self.game_dir / 'anthropic' / 'model-a'
        self.assertEqual((result_dir / 'index.html').read_text(), GAME_HTML)
        meta = tomllib.loads((result_dir / 'meta.toml').read_text())
        self.assertEqual(meta['name'], 'Model A')
        self.assertEqual(meta['prompt_version'], 1)
        self.assertEqual(meta['runner_version'], '9.9.9 (Claude Code)')
        self.assertEqual(meta['api_seconds'], 117)
        self.assertEqual(meta['delivery'], 'file')
        self.assertNotIn('outcome', meta)
        self.assertFalse((self.game_dir / 'anthropic' / 'model-c').exists())  # other batch

        # Agent got an empty folder outside the repo, the prompt on stdin, and the env.
        calls = self.records()
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]['cwd_files'], [])
        self.assertEqual(calls[0]['stdin'], 'Blocks.\n')
        self.assertTrue(Path(calls[0]['cwd']).resolve().is_relative_to(self.runtmp.resolve()))
        self.assertEqual(calls[0]['env']['CLAUDE_CODE_DISABLE_CLAUDE_MDS'], '1')
        self.assertNotEqual(calls[0]['cwd'], calls[1]['cwd'])
        self.assertEqual(list(self.runtmp.iterdir()), [])  # temp folders deleted
        self.assertEqual(len(list((self.logs / 'tetris').iterdir())), 2)

        # The gallery shows it with an unknown outcome.
        result = library.get_game('tetris').result('anthropic', 'model-a')
        self.assertEqual(result.name, 'Model A')
        self.assertEqual(result.outcome, library.UNKNOWN_OUTCOME)

    def test_existing_results_skipped_and_resumed(self):
        self.add_result('tetris', 'anthropic', 'model-a', html='old')
        self.set_scenario(**{'*': clean_step()})
        out, _ = self.call()
        self.assertIn('skipped', out)
        self.assertEqual(len(self.records()), 2)  # model-b and model-c only
        self.assertEqual((self.game_dir / 'anthropic' / 'model-a' / 'index.html').read_text(), 'old')

    def test_force_reruns_and_drops_hand_fields(self):
        self.add_result('tetris', 'anthropic', 'model-a', html='old', meta='outcome = "broken"\n')
        self.set_scenario(**{'*': clean_step()})
        self.call('--only', 'model-a', '--force')
        result_dir = self.game_dir / 'anthropic' / 'model-a'
        self.assertEqual((result_dir / 'index.html').read_text(), GAME_HTML)
        self.assertNotIn('outcome', tomllib.loads((result_dir / 'meta.toml').read_text()))

    def test_failed_forced_rerun_keeps_old_result(self):
        # A model failure on a forced rerun never replaces a real game...
        self.add_result('tetris', 'anthropic', 'model-a', html='old', meta='outcome = "broken"\n')
        self.set_scenario(**{'*': {'events': [init_event(), result_event(text='No game, sorry.')]}})
        out, _ = self.call('--only', 'model-a', '--force')
        self.assertIn('delivered no HTML', out)
        self.assertIn('existing game was kept', out)
        result_dir = self.game_dir / 'anthropic' / 'model-a'
        self.assertEqual((result_dir / 'index.html').read_text(), 'old')
        self.assertEqual((result_dir / 'meta.toml').read_text(), 'outcome = "broken"\n')
        # ...and neither does an infrastructure failure.
        self.set_scenario(**{'*': {'events': [init_event(), result_event(is_error=True, text='Usage limit')],
                                   'exit': 1}})
        self.call('--only', 'model-a', '--force', expect_error=True)
        self.assertEqual((result_dir / 'index.html').read_text(), 'old')
        self.assertEqual((result_dir / 'meta.toml').read_text(), 'outcome = "broken"\n')

    def test_runner_error_stops_batch(self):
        self.set_scenario(**{
            'claude-a': clean_step(),
            'claude-b': {'events': [init_event(), result_event(is_error=True, text='Usage limit reached')],
                         'exit': 1},
            'claude-c': clean_step(),
        })
        out, err = self.call(expect_error=True)
        self.assertIn('Usage limit reached', out)
        self.assertIn('not run', out)
        self.assertIn('run the same command again', out)
        self.assertEqual(len(self.records()), 2)
        self.assertTrue((self.game_dir / 'anthropic' / 'model-a' / 'index.html').exists())
        self.assertFalse((self.game_dir / 'anthropic' / 'model-b').exists())

    def output_limit_step(self, tokens=64000):
        return {'events': [init_event(), result_event(is_error=True, text=OUTPUT_LIMIT_TEXT,
                                                      output_tokens=tokens)], 'exit': 1}

    def test_output_limit_recorded_and_batch_continues(self):
        self.set_scenario(**{'claude-a': self.output_limit_step(), 'claude-b': clean_step()})
        out, err = self.call('--batch', 'b1')
        self.assertIsNone(err)  # a model failure is a result, not an error
        self.assertIn('broken', out)
        self.assertIn('used up its output-token limit', out)
        self.assertIn('recorded in meta.toml', out)
        result_dir = self.game_dir / 'anthropic' / 'model-a'
        self.assertFalse((result_dir / 'index.html').exists())
        meta = tomllib.loads((result_dir / 'meta.toml').read_text())
        self.assertEqual(meta['outcome'], 'broken')
        self.assertEqual(meta['failure'], 'output_limit')
        self.assertIn('exceeded the 64000 output token maximum', meta['failure_detail'])
        self.assertEqual((meta['name'], meta['output_tokens'], meta['prompt_version']), ('Model A', 64000, 1))
        self.assertTrue((self.game_dir / 'anthropic' / 'model-b' / 'index.html').exists())
        self.assertEqual(list(self.runtmp.iterdir()), [])

    def test_recorded_failure_skipped_and_listed(self):
        self.set_scenario(**{'claude-a': self.output_limit_step(), 'claude-b': clean_step()})
        self.call('--batch', 'b1')
        out, _ = self.call('--list', '--batch', 'b1')
        self.assertIn('broken (output_limit)', out)
        out, _ = self.call('--batch', 'b1')
        self.assertIn('already recorded as broken', out)
        self.assertEqual(len(self.records()), 2)  # nothing ran the second time

    def test_forced_rerun_replaces_failure_record(self):
        self.set_scenario(**{'*': self.output_limit_step()})
        self.call('--only', 'model-a')
        meta_path = self.game_dir / 'anthropic' / 'model-a' / 'meta.toml'
        # A new model failure replaces the old record...
        self.set_scenario(**{'*': {'events': [init_event(), result_event(text='No game.')]}})
        self.call('--only', 'model-a', '--force')
        self.assertEqual(tomllib.loads(meta_path.read_text())['failure'], 'no_html')
        # ...and a success replaces it with a real game.
        self.set_scenario(**{'*': clean_step()})
        self.call('--only', 'model-a', '--force')
        self.assertNotIn('failure', tomllib.loads(meta_path.read_text()))
        self.assertTrue((meta_path.parent / 'index.html').exists())

    def test_contaminated_run_not_saved(self):
        step = clean_step()
        step['events'].insert(1, tool_event('Read', file_path=str(self.root / 'arkanoid' / 'anthropic'
                                                                  / 'opus-5.5' / 'index.html')))
        self.set_scenario(**{'*': step})
        out, err = self.call('--only', 'model-a', expect_error=True)
        self.assertIn('contaminated', out)
        self.assertIn('folder kept', out)
        self.assertFalse((self.game_dir / 'anthropic' / 'model-a').exists())
        self.assertEqual(len(list(self.runtmp.iterdir())), 1)  # kept for inspection

    def test_timeout_is_recorded_and_batch_continues(self):
        self.set_scenario(**{'claude-a': {'sleep': 5}, 'claude-b': clean_step()})
        (self.game_dir / 'runs.toml').write_text(
            RUNS_TOML.replace('timeout_minutes = 1', 'timeout_minutes = 0.01'))
        out, err = self.call('--batch', 'b1')
        self.assertIn('stopped after', out)
        self.assertIsNone(err)
        result_dir = self.game_dir / 'anthropic' / 'model-a'
        self.assertFalse((result_dir / 'index.html').exists())
        meta = tomllib.loads((result_dir / 'meta.toml').read_text())
        self.assertEqual((meta['outcome'], meta['failure']), ('broken', 'timeout'))
        self.assertEqual(meta['timeout_minutes'], 0.01)
        self.assertEqual(len(self.records()), 2)

    def test_success_without_init_is_not_saved(self):
        self.set_scenario(**{'*': {'files': {'index.html': GAME_HTML}, 'events': [result_event()]}})
        out, err = self.call('--only', 'model-a', expect_error=True)
        self.assertIn('contaminated: no init event', out)
        self.assertFalse((self.game_dir / 'anthropic' / 'model-a').exists())

    def test_served_model_warning(self):
        self.set_scenario(**{'*': clean_step(model='claude-other')})
        out, _ = self.call('--only', 'model-a')
        self.assertIn('warning: asked for claude-a but claude-other answered', out)
        meta = tomllib.loads((self.game_dir / 'anthropic' / 'model-a' / 'meta.toml').read_text())
        self.assertEqual((meta['model'], meta['served_model']), ('claude-a', 'claude-other'))

    def test_unknown_game_and_missing_runs(self):
        for game in ('pong', 'arkanoid', '..'):  # arkanoid fixture has no runs.toml
            with self.subTest(game=game), self.assertRaises(CommandError):
                call_command('run_game_models', game, stdout=io.StringIO())
