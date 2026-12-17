import datetime
import tempfile
from pathlib import Path

from django.test import SimpleTestCase, override_settings

from . import library

SAMPLE_PNG = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
    b'\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc`\x00'
    b'\x00\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82'
)
SAMPLE_WEBP = b'RIFF\x1a\x00\x00\x00WEBPVP8L\x0e\x00\x00\x00/\x00\x00\x00\x10\x07\x10\x11\x11\x88\x88\xfe\x07\x00'

FULL_META = """\
title = "New Worlds, Shifting Markets & a Farewell"
generated_at = "2026-12-14T07:05:12Z"
image_model = "Nano Banana 3"
agent_model = "Antigravity"
image_aspect_ratio = "16:9"
duration_seconds = 74
cost_usd_estimated = 0.06
tokens_estimated = 6500
image_prompt = \"\"\"
An editorial illustration showing a newly discovered ringed exoplanet in the night sky.
\"\"\"

[[story]]
headline = "Astronomers spot temperate exoplanet"
summary = "Telescope data revealed an Earth-sized planet orbiting a nearby dwarf star."
visual = "Glowing ringed planet in the upper night sky."
source_name = "Reuters"
source_url = "https://www.reuters.com/science/exoplanet"

[[story]]
headline = "Bitcoin slips to a quarterly low"
summary = "Crypto markets fell sharply following macro rate commentary."
visual = "A glowing golden coin sliding down a roller-coaster track."
source_name = "Bloomberg"
source_url = "https://www.bloomberg.com/markets/btc"
"""


def write_edition(root: Path, iso_date: str, meta: str | None = FULL_META, webp: bool = True, png: bool = False):
    year, month, day = iso_date.split('-')
    folder = root / year / month / day
    folder.mkdir(parents=True, exist_ok=True)
    if meta is not None:
        (folder / 'meta.toml').write_text(meta, encoding='utf-8')
    if webp:
        (folder / 'image.webp').write_bytes(SAMPLE_WEBP)
    if png:
        (folder / 'image.png').write_bytes(SAMPLE_PNG)
    return folder


class AyerLibraryTests(SimpleTestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.root = Path(self.tmpdir.name)
        override = override_settings(AYER_LIBRARY_DIR=self.root)
        override.enable()
        self.addCleanup(override.disable)

    def test_empty_library(self):
        self.assertEqual(library.list_editions(), [])
        self.assertIsNone(library.get_edition('2026', '12', '13'))

    def test_discovery_ordering_and_grouping(self):
        write_edition(self.root, '2026-11-30')
        write_edition(self.root, '2026-12-13')
        write_edition(self.root, '2025-12-31')

        editions = library.list_editions()
        self.assertEqual(
            [e.iso_date for e in editions],
            ['2026-12-13', '2026-11-30', '2025-12-31'],
        )
        groups = library.group_by_year_month(editions)
        self.assertEqual([g.year for g in groups], [2026, 2025])
        self.assertEqual([m.month for m in groups[0].months], [12, 11])
        self.assertEqual(groups[0].edition_count, 2)

    def test_incomplete_or_malformed_folders_ignored(self):
        write_edition(self.root, '2026-12-13')
        # Missing image
        write_edition(self.root, '2026-12-12', webp=False, png=False)
        # Missing meta
        write_edition(self.root, '2026-12-11', meta=None, webp=True)
        # Malformed TOML
        write_edition(self.root, '2026-12-10', meta='title = [unclosed', webp=True)
        # Impossible calendar date
        bad = self.root / '2026' / '02' / '30'
        bad.mkdir(parents=True)
        (bad / 'meta.toml').write_text(FULL_META, encoding='utf-8')
        (bad / 'image.webp').write_bytes(SAMPLE_WEBP)

        self.assertEqual([e.iso_date for e in library.list_editions()], ['2026-12-13'])
        self.assertIsNone(library.get_edition('2026', '12', '12'))
        self.assertIsNone(library.get_edition('2026', '12', '10'))
        self.assertIsNone(library.get_edition('2026', '02', '30'))

    def test_webp_preferred_over_png_and_png_fallback(self):
        write_edition(self.root, '2026-12-13', webp=True, png=True)
        write_edition(self.root, '2026-12-12', webp=False, png=True)

        both = library.get_edition('2026', '12', '13')
        self.assertEqual(both.image_file.name, 'image.webp')
        self.assertEqual(both.image_content_type, 'image/webp')

        png_only = library.get_edition('2026', '12', '12')
        self.assertEqual(png_only.image_file.name, 'image.png')
        self.assertEqual(png_only.image_content_type, 'image/png')

    def test_escaping_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as outside:
            secret = Path(outside) / 'secret.webp'
            secret.write_bytes(SAMPLE_WEBP)
            folder = write_edition(self.root, '2026-12-13', webp=False, png=False)
            (folder / 'image.webp').symlink_to(secret)
            self.assertIsNone(library.get_edition('2026', '12', '13'))
            self.assertEqual(library.list_editions(), [])

            # Fallback to valid in-library PNG if webp symlink escapes
            (folder / 'image.png').write_bytes(SAMPLE_PNG)
            edition = library.get_edition('2026', '12', '13')
            self.assertIsNotNone(edition)
            self.assertEqual(edition.image_file.name, 'image.png')

    def test_metrics_formatting_and_precedence(self):
        write_edition(self.root, '2026-12-13')
        est = library.get_edition('2026', '12', '13')
        self.assertEqual(est.duration_label, '1 min 14 s')
        self.assertEqual(est.cost_label, '~$0.06')
        self.assertTrue(est.cost_is_estimate)
        self.assertEqual(est.tokens_label, '~6,500')
        self.assertTrue(est.tokens_is_estimate)

        measured_meta = FULL_META + '\ncost_usd = 0.048\ntotal_tokens = 5820\nduration_seconds = 45\n'
        # Replace earlier duration_seconds by writing a clean meta
        measured_meta = """\
title = "Measured"
duration_seconds = 45
cost_usd = 0.048
cost_usd_estimated = 0.06
total_tokens = 5820
tokens_estimated = 6500
"""
        write_edition(self.root, '2026-12-12', meta=measured_meta)
        measured = library.get_edition('2026', '12', '12')
        self.assertEqual(measured.duration_label, '45 s')
        self.assertEqual(measured.cost_label, '$0.05')
        self.assertFalse(measured.cost_is_estimate)
        self.assertEqual(measured.tokens_label, '5,820')
        self.assertFalse(measured.tokens_is_estimate)

        minimal_meta = 'title = "Minimal"\n'
        write_edition(self.root, '2026-12-11', meta=minimal_meta)
        minimal = library.get_edition('2026', '12', '11')
        self.assertEqual(minimal.cost_label, '')
        self.assertEqual(minimal.tokens_label, '')
        self.assertEqual(minimal.duration_label, '')

    def test_adjacent_editions_across_gaps(self):
        write_edition(self.root, '2026-12-11')
        write_edition(self.root, '2026-12-13')
        write_edition(self.root, '2026-12-14')

        prev_e, next_e = library.adjacent_editions(datetime.date(2026, 12, 13))
        self.assertEqual(prev_e.iso_date, '2026-12-11')
        self.assertEqual(next_e.iso_date, '2026-12-14')

        first_prev, first_next = library.adjacent_editions(datetime.date(2026, 12, 11))
        self.assertIsNone(first_prev)
        self.assertEqual(first_next.iso_date, '2026-12-13')

        last_prev, last_next = library.adjacent_editions(datetime.date(2026, 12, 14))
        self.assertEqual(last_prev.iso_date, '2026-12-13')
        self.assertIsNone(last_next)

    def test_sanitize_url_blocks_unsafe_schemes(self):
        self.assertEqual(library.sanitize_url('https://example.com/news'), 'https://example.com/news')
        self.assertEqual(library.sanitize_url('http://example.com/news'), 'http://example.com/news')
        self.assertEqual(library.sanitize_url('javascript:alert(1)'), '')
        self.assertEqual(library.sanitize_url('data:text/html,hi'), '')
        self.assertEqual(library.sanitize_url('not-a-url'), '')

    def test_optional_image_style_parsing(self):
        styled_meta = 'title = "Styled"\nimage_style = "  Risograph Screenprint  "\n'
        write_edition(self.root, '2026-12-17', meta=styled_meta)
        write_edition(self.root, '2026-12-16', meta='title = "Legacy"\n')

        styled = library.get_edition('2026', '12', '17')
        legacy = library.get_edition('2026', '12', '16')
        self.assertEqual(styled.image_style, 'Risograph Screenprint')
        self.assertEqual(legacy.image_style, '')


class AyerViewTests(SimpleTestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.root = Path(self.tmpdir.name)
        override = override_settings(AYER_LIBRARY_DIR=self.root)
        override.enable()
        self.addCleanup(override.disable)

    def test_empty_index_returns_200_with_message(self):
        response = self.client.get('/ayer/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No editions have been published yet')

    def test_index_features_latest_and_lists_archive(self):
        write_edition(self.root, '2026-12-12', meta=FULL_META.replace('New Worlds', 'Older Day'))
        write_edition(self.root, '2026-12-13')

        response = self.client.get('/ayer/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Latest edition')
        self.assertContains(response, 'Archive')
        self.assertContains(response, '/ayer/2026/12/13/')
        self.assertContains(response, '/ayer/2026/12/12/')
        body = response.content.decode()
        self.assertLess(body.index('/ayer/2026/12/13/'), body.index('/ayer/2026/12/12/'))

    def test_year_and_month_archives(self):
        write_edition(self.root, '2026-11-30')
        write_edition(self.root, '2026-12-13')

        year_resp = self.client.get('/ayer/2026/')
        self.assertEqual(year_resp.status_code, 200)
        self.assertContains(year_resp, '/ayer/2026/12/')
        self.assertContains(year_resp, '/ayer/2026/11/')
        self.assertContains(year_resp, '/ayer/2026/12/13/')
        self.assertContains(year_resp, '/ayer/2026/11/30/')

        month_resp = self.client.get('/ayer/2026/12/')
        self.assertEqual(month_resp.status_code, 200)
        self.assertContains(month_resp, 'December 2026')
        self.assertContains(month_resp, '/ayer/2026/12/13/')
        self.assertNotContains(month_resp, '/ayer/2026/11/30/')

        self.assertEqual(self.client.get('/ayer/2026/05/').status_code, 404)
        self.assertEqual(self.client.get('/ayer/2024/').status_code, 404)

    def test_edition_page_stories_prompt_metrics_navigation_and_breadcrumbs(self):
        write_edition(self.root, '2026-12-11')
        write_edition(self.root, '2026-12-13')
        write_edition(self.root, '2026-12-14')

        response = self.client.get('/ayer/2026/12/13/')
        self.assertEqual(response.status_code, 200)
        # English labels & breadcrumbs
        self.assertContains(response, 'Stories drawn')
        self.assertContains(response, 'Prompt')
        self.assertContains(response, 'Copy prompt')
        self.assertContains(response, 'Duration')
        self.assertContains(response, 'Cost')
        self.assertContains(response, 'Tokens')
        self.assertContains(response, 'href="/ayer/"')
        self.assertContains(response, 'href="/ayer/2026/"')
        self.assertContains(response, 'href="/ayer/2026/12/"')
        # Prompt starts collapsed (<details ...> without open)
        self.assertContains(response, '<details class="game-prompt-box">')
        self.assertContains(response, 'ringed exoplanet in the night sky')
        # Stories & sources
        self.assertContains(response, 'Astronomers spot temperate exoplanet')
        self.assertContains(response, 'https://www.reuters.com/science/exoplanet')
        self.assertContains(response, 'Bitcoin slips to a quarterly low')
        # Metrics
        self.assertContains(response, '1 min 14 s')
        self.assertContains(response, '~$0.06')
        self.assertContains(response, 'estimated API-equivalent')
        self.assertContains(response, '~6,500')
        self.assertContains(response, 'Nano Banana 3')
        # Prev / Next navigation
        self.assertContains(response, '/ayer/2026/12/11/')
        self.assertContains(response, '/ayer/2026/12/14/')

    def test_edition_unsafe_source_url_and_missing_optional_fields(self):
        meta = """\
title = "Minimal Day"

[[story]]
headline = "Unsafe link story"
summary = "Summary stays visible."
source_name = "Bad"
source_url = "javascript:alert(1)"
"""
        write_edition(self.root, '2026-12-13', meta=meta)
        response = self.client.get('/ayer/2026/12/13/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Unsafe link story')
        self.assertContains(response, 'Summary stays visible.')
        self.assertNotContains(response, 'javascript:alert(1)')
        self.assertNotContains(response, 'Copy prompt')
        self.assertNotContains(response, '<dt class="col-sm-3">Cost</dt>')
        self.assertNotContains(response, '<dt class="col-sm-3">Tokens</dt>')

    def test_measured_cost_and_tokens_precedence_in_template(self):
        meta = """\
title = "Measured Day"
cost_usd = 0.048
cost_usd_estimated = 0.06
total_tokens = 5820
tokens_estimated = 6500
"""
        write_edition(self.root, '2026-12-13', meta=meta)
        response = self.client.get('/ayer/2026/12/13/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '$0.05')
        self.assertNotContains(response, '~$0.06')
        self.assertContains(response, 'measured API price')
        self.assertContains(response, '5,820')
        self.assertNotContains(response, '~6,500')

    def test_image_endpoint_webp_vs_png_and_cache_control(self):
        write_edition(self.root, '2026-12-13', webp=True, png=True)
        write_edition(self.root, '2026-12-12', webp=False, png=True)

        webp_resp = self.client.get('/ayer/2026/12/13/image/')
        self.assertEqual(webp_resp.status_code, 200)
        self.assertEqual(webp_resp['Content-Type'], 'image/webp')
        self.assertIn('max-age=', webp_resp['Cache-Control'])
        self.assertEqual(b''.join(webp_resp.streaming_content), SAMPLE_WEBP)

        png_resp = self.client.get('/ayer/2026/12/12/image/')
        self.assertEqual(png_resp.status_code, 200)
        self.assertEqual(png_resp['Content-Type'], 'image/png')
        self.assertIn('max-age=', png_resp['Cache-Control'])
        self.assertEqual(b''.join(png_resp.streaming_content), SAMPLE_PNG)

    def test_invalid_dates_and_traversal_return_404(self):
        write_edition(self.root, '2026-12-13')
        for url in [
            '/ayer/2026/02/30/',
            '/ayer/2026/13/01/',
            '/ayer/2026/12/..%2F..%2F/',
            '/ayer/2026/12/.hidden/',
            '/ayer/2026/12/15/image/',
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_image_style_displayed_when_present_and_omitted_when_absent(self):
        styled_meta = FULL_META.replace(
            'image_model = "Nano Banana 3"',
            'image_model = "Nano Banana 3"\nimage_style = "Risograph Screenprint"',
        )
        write_edition(self.root, '2026-12-17', meta=styled_meta)
        write_edition(self.root, '2026-12-16', meta=FULL_META)

        # Index features styled latest edition and archive card
        index_resp = self.client.get('/ayer/')
        self.assertEqual(index_resp.status_code, 200)
        self.assertContains(index_resp, 'Risograph Screenprint', count=2)
        self.assertContains(index_resp, 'bi-palette', count=2)

        # Year and month archive pages show the style badge only on the styled card
        for archive_url in ('/ayer/2026/', '/ayer/2026/12/'):
            with self.subTest(url=archive_url):
                archive_resp = self.client.get(archive_url)
                self.assertEqual(archive_resp.status_code, 200)
                self.assertContains(archive_resp, 'Risograph Screenprint', count=1)
                self.assertContains(archive_resp, 'bi-palette', count=1)

        # Styled edition page renders the Style row under Generation details
        styled_resp = self.client.get('/ayer/2026/12/17/')
        self.assertEqual(styled_resp.status_code, 200)
        self.assertContains(styled_resp, '<dt class="col-sm-3">Style</dt>')
        self.assertContains(styled_resp, '<dd class="col-sm-9">Risograph Screenprint</dd>')

        # Legacy edition without image_style omits the Style row
        legacy_resp = self.client.get('/ayer/2026/12/16/')
        self.assertEqual(legacy_resp.status_code, 200)
        self.assertNotContains(legacy_resp, '<dt class="col-sm-3">Style</dt>')


class ValidateAyerCommandTests(SimpleTestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.root = Path(self.tmpdir.name)
        override = override_settings(AYER_LIBRARY_DIR=self.root)
        override.enable()
        self.addCleanup(override.disable)

    def run_validate(self, *args):
        from io import StringIO
        from django.core.management import call_command

        out = StringIO()
        call_command('validate_ayer', *args, stdout=out)
        return out.getvalue()

    def test_empty_library_is_valid(self):
        output = self.run_validate()
        self.assertIn('Validated 0 Ayer editions', output)

    def test_valid_single_and_all_editions(self):
        write_edition(self.root, '2026-12-13')
        self.assertIn('2026-12-13 is valid', self.run_validate('--date', '2026-12-13'))
        self.assertIn('Validated 1 Ayer edition', self.run_validate())

    def test_missing_image_or_empty_stories_fails(self):
        from django.core.management.base import CommandError

        write_edition(self.root, '2026-12-13', webp=False, png=False)
        with self.assertRaises(CommandError) as ctx:
            self.run_validate('--date', '2026-12-13')
        self.assertIn('missing image.webp or image.png', str(ctx.exception))

        no_stories = 'title = "No stories"\nimage_prompt = "A scene"\n'
        write_edition(self.root, '2026-12-12', meta=no_stories)
        with self.assertRaises(CommandError) as ctx:
            self.run_validate('--date', '2026-12-12')
        self.assertIn('at least one [[story]]', str(ctx.exception))

    def test_unsafe_source_url_and_negative_metrics_fail(self):
        from django.core.management.base import CommandError

        bad_meta = """\
title = "Bad"
image_prompt = "Prompt"
duration_seconds = -5
cost_usd_estimated = -0.1

[[story]]
headline = "Headline"
summary = "Summary"
source_url = "javascript:alert(1)"
"""
        write_edition(self.root, '2026-12-13', meta=bad_meta)
        with self.assertRaises(CommandError) as ctx:
            self.run_validate('--date', '2026-12-13')
        message = str(ctx.exception)
        self.assertIn('source_url', message)
        self.assertIn('duration_seconds', message)
        self.assertIn('cost_usd_estimated', message)

    def test_invalid_date_argument_fails(self):
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            self.run_validate('--date', '2026-02-30')

    def test_optional_image_style_validation(self):
        from django.core.management.base import CommandError

        valid_meta = FULL_META.replace(
            'image_model = "Nano Banana 3"',
            'image_model = "Nano Banana 3"\nimage_style = "Ligne Claire Comic"',
        )
        write_edition(self.root, '2026-12-17', meta=valid_meta)
        self.assertIn('2026-12-17 is valid', self.run_validate('--date', '2026-12-17'))

        # Omitted image_style stays valid (backward compatibility)
        write_edition(self.root, '2026-12-16', meta=FULL_META)
        self.assertIn('2026-12-16 is valid', self.run_validate('--date', '2026-12-16'))

        # Blank string fails
        blank_meta = FULL_META.replace(
            'image_model = "Nano Banana 3"',
            'image_model = "Nano Banana 3"\nimage_style = "   "',
        )
        write_edition(self.root, '2026-12-18', meta=blank_meta)
        with self.assertRaises(CommandError) as ctx:
            self.run_validate('--date', '2026-12-18')
        self.assertIn('"image_style" must be a non-empty string', str(ctx.exception))

        # Non-string value fails
        non_str_meta = FULL_META.replace(
            'image_model = "Nano Banana 3"',
            'image_model = "Nano Banana 3"\nimage_style = 123',
        )
        write_edition(self.root, '2026-12-19', meta=non_str_meta)
        with self.assertRaises(CommandError) as ctx:
            self.run_validate('--date', '2026-12-19')
        self.assertIn('"image_style" must be a non-empty string', str(ctx.exception))


