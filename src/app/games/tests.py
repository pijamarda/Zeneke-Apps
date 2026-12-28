import datetime
import os
import re
import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from . import library

GAME_HTML = '<!doctype html><title>t</title><script>/* game */</script>'


class LibraryFixture(SimpleTestCase):
    """A temporary content folder with a small, known set of games."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.root = self.tmp / 'library'
        self.root.mkdir()
        override = override_settings(GAMES_LIBRARY_DIR=self.root)
        override.enable()
        self.addCleanup(override.disable)

        self.add_game('arkanoid', 'Arkanoid', version=2, rules=20, prompt='Build it.\n1. Rule one.\n')
        self.add_result('arkanoid', 'anthropic', 'opus-5.5', meta='''
name = "Opus 5.5"
date = 2026-12-03
prompt_version = 2
outcome = "first-try"
rules_met = 18
note = "Great paddle."
''')
        self.add_result('arkanoid', 'anthropic', 'sonnet-5.5', meta='''
name = "Sonnet 5.5"
prompt_version = 1
outcome = "with-fixes"
''')
        self.add_result('arkanoid', 'openai', 'gpt-x')  # no notes
        self.add_game('tetris', 'Tetris', version=1, rules=10, prompt='Blocks.\n')

    def add_game(self, slug, name, version, rules, prompt):
        folder = self.root / slug
        folder.mkdir()
        (folder / 'game.toml').write_text(
            f'name = "{name}"\nprompt_version = {version}\nrules_total = {rules}\n'
        )
        (folder / 'prompt.md').write_text(prompt)

    def add_result(self, game, vendor, model, meta=None, html=GAME_HTML):
        folder = self.root / game / vendor / model
        folder.mkdir(parents=True)
        if html is not None:
            (folder / 'index.html').write_text(html)
        if meta is not None:
            (folder / 'meta.toml').write_text(meta)
        return folder


class LibraryLoaderTests(LibraryFixture):
    def test_lists_games_with_their_results(self):
        games = library.list_games()
        self.assertEqual([g.slug for g in games], ['arkanoid', 'tetris'])
        self.assertEqual(len(games[0].results), 3)
        self.assertEqual(games[1].results, [])

    def test_groups_results_by_vendor(self):
        game = library.get_game('arkanoid')
        groups = game.vendors()
        self.assertEqual([(g.name, len(g.results)) for g in groups], [('Anthropic', 2), ('OpenAI', 1)])

    def test_meta_fields(self):
        result = library.get_game('arkanoid').result('anthropic', 'opus-5.5')
        self.assertEqual(result.name, 'Opus 5.5')
        self.assertEqual(result.date, datetime.date(2026, 12, 3))
        self.assertEqual(result.prompt_version, 2)
        self.assertEqual(result.outcome_label, 'A la primera')
        self.assertEqual(result.rules_met, 18)
        self.assertEqual(result.note, 'Great paddle.')
        self.assertFalse(result.old_prompt)

    def test_old_prompt_flag(self):
        result = library.get_game('arkanoid').result('anthropic', 'sonnet-5.5')
        self.assertTrue(result.old_prompt)

    def test_missing_meta_falls_back_to_folder_name(self):
        result = library.get_game('arkanoid').result('openai', 'gpt-x')
        self.assertEqual(result.name, 'gpt-x')
        self.assertIsNone(result.date)
        self.assertEqual(result.outcome, library.UNKNOWN_OUTCOME)
        self.assertFalse(result.old_prompt)

    def test_malformed_meta_is_logged_and_ignored(self):
        self.add_result('tetris', 'google', 'gem', meta='name = "unterminated\n')
        with self.assertLogs('games.library', level='WARNING'):
            result = library.get_game('tetris').result('google', 'gem')
        self.assertEqual(result.name, 'gem')

    def test_unknown_outcome(self):
        self.add_result('tetris', 'google', 'gem', meta='outcome = "amazing"\n')
        result = library.get_game('tetris').result('google', 'gem')
        self.assertEqual(result.outcome_label, 'Desconocido')

    def test_folder_without_game_file_is_ignored(self):
        self.add_result('tetris', 'google', 'empty', meta='name = "Empty"\n', html=None)
        self.assertIsNone(library.get_game('tetris').result('google', 'empty'))

    def test_hidden_and_non_slug_entries_are_skipped(self):
        self.add_result('tetris', '.hidden', 'model')
        self.add_result('tetris', 'Google', 'model')
        self.assertEqual(library.get_game('tetris').results, [])

    def test_game_needs_prompt_and_info(self):
        (self.root / 'pong').mkdir()
        (self.root / 'pong' / 'prompt.md').write_text('Pong.')
        self.assertIsNone(library.get_game('pong'))
        self.assertNotIn('pong', [g.slug for g in library.list_games()])

    def test_vendor_display_name_fallback(self):
        self.assertEqual(library.vendor_name('openai'), 'OpenAI')
        self.assertEqual(library.vendor_name('some-lab'), 'Some Lab')


FAILURE_META = '''
name = "Haiku 5.5"
prompt_version = 1
outcome = "broken"
failure = "output_limit"
failure_detail = "runner error (exit 1): exceeded the 64000 output token maximum"
'''

EVALUATION = '''
evaluator_version = 1
prompt_version = 1
rules_total = 10
rules_met = 8
outcome = "first-try"

[[rule]]
number = 7
pass = false
source = "judge"
evidence = "No pause overlay is drawn."

[[rule]]
number = 3
pass = false
source = "static"
evidence = "line 12: localStorage.setItem"

[[rule]]
number = 1
pass = true
source = "judge"
evidence = "Single file."
'''


class FailureAndEvaluationTests(LibraryFixture):
    def test_failure_record_is_listed_as_broken(self):
        self.add_result('tetris', 'anthropic', 'haiku', meta=FAILURE_META, html=None)
        result = library.get_game('tetris').result('anthropic', 'haiku')
        self.assertIsNotNone(result)
        self.assertFalse(result.has_game)
        self.assertEqual(result.outcome, 'broken')
        self.assertFalse(result.outcome_is_auto)
        self.assertIn('límite de tokens', result.failure_label)

    def test_notes_only_folder_still_ignored(self):
        self.add_result('tetris', 'anthropic', 'notes', meta='name = "N"\noutcome = "broken"\n', html=None)
        self.assertIsNone(library.get_game('tetris').result('anthropic', 'notes'))

    def test_failure_pages(self):
        self.add_result('tetris', 'anthropic', 'haiku', meta=FAILURE_META, html=None)
        page = self.client.get(reverse('games:result', args=['tetris', 'anthropic', 'haiku']))
        self.assertContains(page, 'No hay juego')
        self.assertContains(page, 'exceeded the 64000 output token maximum')
        self.assertNotContains(page, '<iframe')
        self.assertNotContains(page, reverse('games:play', args=['tetris', 'anthropic', 'haiku']))
        self.assertEqual(self.client.get(
            reverse('games:play', args=['tetris', 'anthropic', 'haiku'])).status_code, 404)
        self.assertContains(self.client.get(reverse('games:game', args=['tetris'])), 'Roto')

    def test_only_automatic_values(self):
        folder = self.add_result('tetris', 'anthropic', 'auto', meta='name = "Auto"\nprompt_version = 1\n')
        (folder / 'evaluation.toml').write_text(EVALUATION)
        result = library.get_game('tetris').result('anthropic', 'auto')
        self.assertEqual((result.outcome, result.outcome_is_auto), ('first-try', True))
        self.assertEqual((result.rules_met, result.rules_met_is_auto), (8, True))
        self.assertEqual([r.number for r in result.failed_rules], [3, 7])
        page = self.client.get(reverse('games:result', args=['tetris', 'anthropic', 'auto']))
        self.assertContains(page, '(auto)')
        self.assertContains(page, 'Regla 3')
        self.assertContains(page, 'line 12: localStorage.setItem')
        self.assertContains(page, 'Regla 7')
        self.assertContains(page, 'No pause overlay is drawn.')
        self.assertNotContains(page, 'Regla 1<')
        self.assertContains(self.client.get(reverse('games:game', args=['tetris'])), '8/10 reglas')

    def test_manual_values_win(self):
        folder = self.add_result('tetris', 'anthropic', 'manual', meta=(
            'name = "Manual"\nprompt_version = 1\noutcome = "with-fixes"\nrules_met = 10\n'))
        (folder / 'evaluation.toml').write_text(EVALUATION)
        result = library.get_game('tetris').result('anthropic', 'manual')
        self.assertEqual((result.outcome, result.outcome_is_auto), ('with-fixes', False))
        self.assertEqual((result.rules_met, result.rules_met_is_auto), (10, False))
        page = self.client.get(reverse('games:result', args=['tetris', 'anthropic', 'manual']))
        self.assertNotContains(page, '(auto)')
        self.assertContains(page, 'Regla 7')  # failed rules are still listed

    def test_broken_evaluation_file_is_ignored(self):
        folder = self.add_result('tetris', 'anthropic', 'bad', meta='name = "Bad"\n')
        (folder / 'evaluation.toml').write_text('rules_met = "unterminated\n')
        with self.assertLogs('games.library', level='WARNING'):
            result = library.get_game('tetris').result('anthropic', 'bad')
        self.assertEqual((result.outcome, result.rules_met), (library.UNKNOWN_OUTCOME, None))
        (folder / 'evaluation.toml').write_text('rule = "nope"\n')
        with self.assertLogs('games.library', level='WARNING'):
            self.assertEqual(library.get_game('tetris').result('anthropic', 'bad').failed_rules, [])

    def test_partial_evaluation_gives_no_score(self):
        folder = self.add_result('tetris', 'anthropic', 'partial', meta='name = "P"\nprompt_version = 1\n')
        (folder / 'evaluation.toml').write_text(EVALUATION.replace('rules_met = 8', 'rules_met = 2\nrules_unknown = 8'))
        result = library.get_game('tetris').result('anthropic', 'partial')
        self.assertIsNone(result.rules_met)
        self.assertEqual((result.outcome, result.outcome_is_auto), ('first-try', True))
        self.assertEqual([r.number for r in result.failed_rules], [3, 7])

    def test_run_and_judge_costs_are_shown(self):
        folder = self.add_result('tetris', 'anthropic', 'costly', meta=(
            'name = "C"\nprompt_version = 1\ncost_usd = 0.14586373\noutput_tokens = 95665\napi_seconds = 404\n'))
        (folder / 'evaluation.toml').write_text(EVALUATION.replace('outcome =', 'judge_cost_usd = 0.2362\noutcome ='))
        result = library.get_game('tetris').result('anthropic', 'costly')
        self.assertEqual((result.cost_label, result.judge_cost_label, result.time_label),
                         ('$0.15', '$0.24', '6 min 44 s'))
        page = self.client.get(reverse('games:result', args=['tetris', 'anthropic', 'costly']))
        for text in ('$0.15', '95665', '6 min 44 s', 'Coste de la evaluación', '$0.24'):
            self.assertContains(page, text)
        self.assertContains(self.client.get(reverse('games:game', args=['tetris'])), '$0.15')

    def test_cost_formats_and_missing_cost(self):
        self.assertEqual([library.format_cost(v) for v in (None, 0.004, 0.0, 1.5)], ['', '<$0.01', '<$0.01', '$1.50'])
        folder = self.add_result('tetris', 'anthropic', 'byhand', meta='name = "H"\ncost_usd = "lots"\n')
        result = library.get_game('tetris').result('anthropic', 'byhand')
        self.assertEqual((result.cost_usd, result.cost_label, result.time_label), (None, '', ''))
        page = self.client.get(reverse('games:result', args=['tetris', 'anthropic', 'byhand']))
        self.assertNotContains(page, 'Coste')

    def test_estimated_cost_is_marked(self):
        self.add_result('tetris', 'anthropic', 'old', meta='name = "O"\ncost_usd_estimated = 2.12\n')
        self.add_result('tetris', 'anthropic', 'both', meta='name = "B"\ncost_usd = 0.5\ncost_usd_estimated = 9.0\n')
        game = library.get_game('tetris')
        old, both = game.result('anthropic', 'old'), game.result('anthropic', 'both')
        self.assertEqual((old.cost_label, old.cost_is_estimate), ('~$2.12', True))
        self.assertEqual((both.cost_label, both.cost_is_estimate), ('$0.50', False))  # measured wins
        page = self.client.get(reverse('games:result', args=['tetris', 'anthropic', 'old']))
        self.assertContains(page, '~$2.12')
        self.assertContains(page, 'estimado a partir de los tokens de salida')

    def test_metrics_show_on_card_and_result_page(self):
        folder = self.add_result('tetris', 'anthropic', 'lander', meta='name = "L"\nprompt_version = 1\n')
        (folder / 'evaluation.toml').write_text(EVALUATION + (
            '\n[[metric]]\nid = "autopilot"\nlabel = "Autopilot"\nvalue = 7\ntotal = 10\n'
            '\n[[metric]]\nid = "broken"\nlabel = "Broken"\nvalue = 12\ntotal = 10\n'
            '\n[[metric]]\nid = "nolabel"\nvalue = 1\ntotal = 2\n'))
        with self.assertLogs('games.library', level='WARNING') as logs:
            result = library.get_game('tetris').result('anthropic', 'lander')
        self.assertEqual([(m.id, m.label, m.value, m.total) for m in result.metrics],
                         [('autopilot', 'Autopilot', 7, 10)])
        self.assertEqual(len(logs.records), 2)
        card = self.client.get(reverse('games:game', args=['tetris']))
        self.assertContains(card, 'Autopilot 7/10')
        self.assertNotContains(card, 'Broken')
        page = self.client.get(reverse('games:result', args=['tetris', 'anthropic', 'lander']))
        self.assertContains(page, '<dt class="col-sm-3">Autopilot</dt>', html=False)
        self.assertContains(page, '7/10')

    def test_no_metrics_no_badge(self):
        folder = self.add_result('tetris', 'anthropic', 'auto', meta='name = "Auto"\nprompt_version = 1\n')
        (folder / 'evaluation.toml').write_text(EVALUATION)
        self.assertEqual(library.get_game('tetris').result('anthropic', 'auto').metrics, [])
        self.assertNotContains(self.client.get(reverse('games:game', args=['tetris'])), 'bi-robot')

    def test_shipped_pacman_cards_have_no_metric_badges(self):
        with self.settings(GAMES_LIBRARY_DIR=Path(settings.BASE_DIR) / 'games' / 'library'):
            self.assertNotContains(self.client.get('/games/pacman/'), 'bi-robot')

    def test_evaluation_for_another_prompt_version_is_ignored(self):
        folder = self.add_result('tetris', 'anthropic', 'old', meta='name = "Old"\nprompt_version = 2\n')
        (folder / 'evaluation.toml').write_text(EVALUATION)
        result = library.get_game('tetris').result('anthropic', 'old')
        self.assertIsNone(result.rules_met)
        self.assertEqual(result.failed_rules, [])


class LibraryContainmentTests(LibraryFixture):
    def setUp(self):
        super().setUp()
        self.outside = self.tmp / 'outside'
        self.outside.mkdir()
        (self.outside / 'index.html').write_text('secret')
        (self.outside / 'game.toml').write_text('name = "Outside"\n')
        (self.outside / 'prompt.md').write_text('secret prompt')

    def test_symlinked_result_outside_library_is_ignored(self):
        os.symlink(self.outside, self.root / 'tetris' / 'evil-vendor', target_is_directory=True)
        (self.root / 'tetris' / 'linkvendor').mkdir()
        os.symlink(self.outside, self.root / 'tetris' / 'linkvendor' / 'model', target_is_directory=True)
        self.assertEqual(library.get_game('tetris').results, [])

    def test_symlinked_game_file_outside_library_is_ignored(self):
        folder = self.add_result('tetris', 'google', 'gem', html=None)
        os.symlink(self.outside / 'index.html', folder / 'index.html')
        self.assertIsNone(library.get_game('tetris').result('google', 'gem'))

    def test_symlinked_game_outside_library_is_ignored(self):
        os.symlink(self.outside, self.root / 'outside-game', target_is_directory=True)
        self.assertIsNone(library.get_game('outside-game'))
        self.assertNotIn('outside-game', [g.slug for g in library.list_games()])

    def test_dotdot_slug_is_rejected(self):
        self.assertIsNone(library.get_game('..'))
        self.assertIsNone(library.get_game('../outside'))


class GalleryPageTests(LibraryFixture):
    def test_index_lists_games_with_counts(self):
        response = self.client.get(reverse('games:index'))
        self.assertContains(response, reverse('games:game', args=['arkanoid']))
        self.assertContains(response, '3 resultados')
        self.assertContains(response, '0 resultados')

    def test_game_page_shows_prompt_verbatim_and_version(self):
        response = self.client.get(reverse('games:game', args=['arkanoid']))
        self.assertContains(response, 'Build it.\n1. Rule one.\n')
        self.assertContains(response, 'v2')

    def test_game_page_prompt_starts_collapsed_above_results(self):
        response = self.client.get(reverse('games:game', args=['arkanoid']))
        content = response.content.decode()
        details = content.index('<details class="game-prompt-box">')
        prompt = content.index('id="prompt-text"')
        closing = content.index('</details>')
        self.assertLess(details, prompt)
        self.assertLess(prompt, closing)
        self.assertNotIn('<details class="game-prompt-box" open', content)
        summary_end = content.index('</summary>')
        self.assertLess(summary_end, prompt)
        copy_button = content.index('id="copy-prompt"')
        self.assertGreater(copy_button, closing)
        self.assertLess(copy_button, content.index('Resultados'))

    def test_game_page_groups_results_by_vendor(self):
        response = self.client.get(reverse('games:game', args=['arkanoid']))
        content = response.content.decode()
        self.assertContains(response, reverse('games:vendor', args=['arkanoid', 'anthropic']))
        self.assertContains(response, reverse('games:vendor', args=['arkanoid', 'openai']))
        self.assertLess(content.index('Opus 5.5'), content.index('gpt-x'))
        self.assertContains(response, reverse('games:result', args=['arkanoid', 'anthropic', 'opus-5.5']))
        self.assertContains(response, 'A la primera')
        self.assertContains(response, '18/20 reglas')
        self.assertContains(response, 'Prompt antiguo (v1)')

    def test_game_without_results(self):
        response = self.client.get(reverse('games:game', args=['tetris']))
        self.assertContains(response, 'Blocks.')
        self.assertContains(response, 'Todavía no hay resultados')

    def test_vendor_page_filters(self):
        response = self.client.get(reverse('games:vendor', args=['arkanoid', 'anthropic']))
        self.assertContains(response, 'Opus 5.5')
        self.assertContains(response, 'Sonnet 5.5')
        self.assertNotContains(response, 'gpt-x')

    def test_result_page_with_full_notes(self):
        response = self.client.get(reverse('games:result', args=['arkanoid', 'anthropic', 'opus-5.5']))
        for text in ['Opus 5.5', 'Anthropic', '2026-12-03', 'v2', 'A la primera', '18/20', 'Great paddle.']:
            self.assertContains(response, text)
        self.assertContains(response, reverse('games:play', args=['arkanoid', 'anthropic', 'opus-5.5']))

    def test_result_page_without_notes(self):
        response = self.client.get(reverse('games:result', args=['arkanoid', 'openai', 'gpt-x']))
        self.assertContains(response, '<h1 class="h3 fw-bold m-0">gpt-x', status_code=200)
        self.assertContains(response, 'Desconocido')
        self.assertNotContains(response, 'Reglas cumplidas')

    def test_result_page_marks_old_prompt(self):
        response = self.client.get(reverse('games:result', args=['arkanoid', 'anthropic', 'sonnet-5.5']))
        self.assertContains(response, 'Prompt antiguo')

    def test_result_iframe_is_sandboxed_without_same_origin(self):
        response = self.client.get(reverse('games:result', args=['arkanoid', 'anthropic', 'opus-5.5']))
        match = re.search(r'<iframe[^>]*sandbox="([^"]*)"', response.content.decode())
        self.assertIsNotNone(match)
        self.assertIn('allow-scripts', match.group(1).split())
        self.assertNotIn('allow-same-origin', match.group(1))

    def test_breadcrumbs_on_result_page(self):
        response = self.client.get(reverse('games:result', args=['arkanoid', 'anthropic', 'opus-5.5']))
        for url in ['/games/', '/games/arkanoid/', '/games/arkanoid/anthropic/']:
            self.assertContains(response, f'href="{url}"')

    def test_breadcrumbs_on_game_and_vendor_pages(self):
        game_page = self.client.get('/games/arkanoid/')
        self.assertContains(game_page, 'class="breadcrumb')
        self.assertContains(game_page, 'href="/games/"')
        vendor_page = self.client.get('/games/arkanoid/anthropic/')
        self.assertContains(vendor_page, 'href="/games/"')
        self.assertContains(vendor_page, 'href="/games/arkanoid/"')

    def test_every_level_is_public(self):
        urls = [
            '/games/', '/games/arkanoid/', '/games/arkanoid/anthropic/',
            '/games/arkanoid/anthropic/opus-5.5/', '/games/arkanoid/anthropic/opus-5.5/play/',
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_encoded_slash_is_just_a_separator(self):
        # The server decodes %2F before routing, so this is the ordinary result URL.
        self.assertEqual(self.client.get('/games/arkanoid/anthropic%2Fopus-5.5/').status_code, 200)

    def test_model_slug_with_dot(self):
        self.add_result('tetris', 'anthropic', 'sonnet-5.5')
        self.assertEqual(self.client.get('/games/tetris/anthropic/sonnet-5.5/').status_code, 200)

    def test_not_found(self):
        urls = [
            '/games/pong/',
            '/games/arkanoid/google/',
            '/games/arkanoid/anthropic/missing/',
            '/games/arkanoid/anthropic/missing/play/',
            '/games/tetris/anthropic/',
            '/games/../',
            '/games/arkanoid/../tetris/',
            '/games/.hidden/',
            '/games/arkanoid/.anthropic/',
            '/games/Arkanoid/',
            '/games/arkanoid/anthropic/opus-5.5%2F..%2F..%2F/',
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)


class SandboxHeaderTests(LibraryFixture):
    def play(self):
        return self.client.get(reverse('games:play', args=['arkanoid', 'anthropic', 'opus-5.5']))

    def test_raw_file_is_served_as_html(self):
        response = self.play()
        self.assertEqual(response.content.decode(), GAME_HTML)
        self.assertTrue(response['Content-Type'].startswith('text/html'))

    def test_raw_file_csp_sandboxes_without_same_origin(self):
        csp = self.play()['Content-Security-Policy']
        self.assertIn('sandbox allow-scripts', csp)
        self.assertNotIn('allow-same-origin', csp)
        self.assertIn("connect-src 'none'", csp)
        self.assertIn("default-src 'none'", csp)

    def test_raw_file_allows_same_origin_framing_only(self):
        response = self.play()
        self.assertEqual(response['X-Frame-Options'], 'SAMEORIGIN')
        self.assertIn("frame-ancestors 'self'", response['Content-Security-Policy'])

    def test_gallery_pages_still_refuse_framing(self):
        for url in ['/games/', '/games/arkanoid/anthropic/opus-5.5/']:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response['X-Frame-Options'], 'DENY')
                self.assertFalse(response.has_header('Content-Security-Policy'))


class ShippedLibraryTests(SimpleTestCase):
    """Checks the real content folder that ships with the app."""

    def test_arkanoid_prompt_v1(self):
        self.assertEqual(Path(settings.GAMES_LIBRARY_DIR), Path(settings.BASE_DIR) / 'games' / 'library')
        game = library.get_game('arkanoid')
        self.assertIsNotNone(game)
        self.assertIn('arkanoid', [g.slug for g in library.list_games()])
        self.assertEqual(game.prompt_version, 1)
        self.assertEqual(game.rules_total, 20)
        numbers = [int(n) for n in re.findall(r'^(\d+)\. ', game.prompt, flags=re.MULTILINE)]
        self.assertEqual(numbers, list(range(1, 21)))
        self.assertIn('ONE self-contained HTML file', game.prompt)
        self.assertIn('Do not use localStorage', game.prompt)

    def test_arkanoid_page_after_deploy(self):
        response = self.client.get('/games/arkanoid/')
        self.assertContains(response, 'v1')
        self.assertContains(response, '20. Keep the code readable')

    def test_pacman_prompt_v1(self):
        game = library.get_game('pacman')
        self.assertIsNotNone(game)
        self.assertIn('pacman', [g.slug for g in library.list_games()])
        self.assertEqual(game.name, 'Pac-Man')
        self.assertEqual(game.prompt_version, 1)
        self.assertEqual(game.rules_total, 25)
        numbers = [int(n) for n in re.findall(r'^(\d+)\. ', game.prompt, flags=re.MULTILINE)]
        self.assertEqual(numbers, list(range(1, 26)))
        self.assertIn('ONE self-contained HTML file', game.prompt)
        self.assertIn('Do not use localStorage', game.prompt)
        self.assertIn('window.gameState', game.prompt)

    def test_pacman_page_after_deploy(self):
        response = self.client.get('/games/pacman/')
        self.assertContains(response, 'v1')
        self.assertContains(response, '25. Expose the live game state as window.gameState')

    def test_lander_prompt_v1(self):
        game = library.get_game('lunar-lander')
        self.assertIsNotNone(game)
        self.assertIn('lunar-lander', [g.slug for g in library.list_games()])
        self.assertEqual(game.name, 'Lunar Lander')
        self.assertEqual(game.prompt_version, 1)
        self.assertEqual(game.rules_total, 26)
        self.assertEqual(game.play_tests, 'lander')
        numbers = [int(n) for n in re.findall(r'^(\d+)\. ', game.prompt, flags=re.MULTILINE)]
        self.assertEqual(numbers, list(range(1, 27)))
        self.assertIn('ONE self-contained HTML file', game.prompt)
        self.assertIn('Do not use localStorage', game.prompt)
        for name in ('window.lander', 'reset(seed)', 'place(', 'step(ticks, input)', 'setAutopilot(on)', 'state()'):
            self.assertIn(name, game.prompt)

    def test_lander_page_after_deploy(self):
        response = self.client.get('/games/lunar-lander/')
        self.assertContains(response, 'v1')
        self.assertContains(response, '26. Expose window.lander')

    def test_older_games_keep_the_gamestate_play_tests(self):
        self.assertEqual(library.get_game('pacman').play_tests, 'gamestate')
        self.assertEqual(library.get_game('arkanoid').play_tests, 'gamestate')


PNG = b'\x89PNG\r\n\x1a\n' + b'picture'


class PictureTests(LibraryFixture):
    """cover.png / screenshot.png: which one is used, how it is served, and the cards."""

    def folder(self, model='opus-5.5'):
        return self.root / 'arkanoid' / 'anthropic' / model

    def picture_of(self, model='opus-5.5'):
        return library.get_game('arkanoid').result('anthropic', model).picture_file

    def picture_url(self, model='opus-5.5'):
        return reverse('games:picture', args=['arkanoid', 'anthropic', model])

    def test_cover_wins_over_screenshot(self):
        (self.folder() / 'screenshot.png').write_bytes(PNG)
        self.assertEqual(self.picture_of().name, 'screenshot.png')
        (self.folder() / 'cover.png').write_bytes(PNG)
        self.assertEqual(self.picture_of().name, 'cover.png')

    def test_no_picture(self):
        self.assertIsNone(self.picture_of())

    def test_symlinked_picture_outside_library_is_ignored(self):
        outside = self.tmp / 'outside.png'
        outside.write_bytes(b'secret')
        os.symlink(outside, self.folder() / 'cover.png')
        self.assertIsNone(self.picture_of())
        (self.folder() / 'screenshot.png').write_bytes(PNG)
        self.assertEqual(self.picture_of().name, 'screenshot.png')
        self.assertEqual(b''.join(self.client.get(self.picture_url()).streaming_content), PNG)

    def test_picture_is_public_png_with_cache(self):
        (self.folder() / 'screenshot.png').write_bytes(PNG)
        response = self.client.get(self.picture_url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/png')
        self.assertIn('max-age', response['Cache-Control'])
        self.assertEqual(b''.join(response.streaming_content), PNG)

    def test_picture_404s(self):
        self.assertEqual(self.client.get(self.picture_url()).status_code, 404)
        self.assertEqual(self.client.get(self.picture_url('nope')).status_code, 404)

    def test_cards_show_the_picture_or_a_placeholder(self):
        (self.folder() / 'screenshot.png').write_bytes(PNG)
        self.add_result('arkanoid', 'anthropic', 'broken-one', html=None,
                        meta='name = "Broken"\nfailure = "no_html"\n')
        pages = [(reverse('games:game', args=['arkanoid']), 3),  # Sonnet 5.5, Broken, gpt-x
                 (reverse('games:vendor', args=['arkanoid', 'anthropic']), 2)]
        for url, placeholders in pages:
            with self.subTest(url=url):
                content = self.client.get(url).content.decode()
                self.assertRegex(content, re.escape(self.picture_url()) + r'\?v=\d+" alt="Opus 5.5" loading="lazy"')
                self.assertNotIn(self.picture_url('broken-one'), content)
                self.assertNotIn(self.picture_url('sonnet-5.5'), content)
                self.assertEqual(content.count('Sin captura'), placeholders)
