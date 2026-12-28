"""Score a game's gallery results against its numbered rules, without playing them.

    python manage.py evaluate_game_results arkanoid
    python manage.py evaluate_game_results pacman --only anthropic/claude-opus-5-5 --force
    python manage.py evaluate_game_results arkanoid --no-judge
    python manage.py evaluate_game_results arkanoid --screenshots-only

Writes <result>/evaluation.toml, and <result>/screenshot.png (the start screen)
whenever the browser runs; never touches meta.toml or a hand-made cover.png. Runs on the owner's
machine, with claude installed and signed in for the judge, and the optional
`eval` dependency group (Playwright) for the browser checks.
See games/library/README.md.
"""
import os
import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from games import browser_checks, evaluation, judge, library, runner

from .run_game_models import LOGS_DIR


SCREENSHOT_FILE = 'screenshot.png'  # written here; a hand-made cover.png is never touched


def save_screenshot(source, result_dir):
    """Copy a start-screen picture to <result>/screenshot.png, replacing any earlier one."""
    dest = Path(result_dir) / SCREENSHOT_FILE
    if dest.is_symlink():
        dest.unlink()  # never write through a link to somewhere else
    shutil.copyfile(source, dest)


class Command(BaseCommand):
    help = "Score a game's results against the numbered rules of its prompt."

    def add_arguments(self, parser):
        parser.add_argument('game', help='game folder name, e.g. arkanoid')
        parser.add_argument('--only', action='append', metavar='VENDOR/SLUG',
                            help='only this result, e.g. anthropic/claude-opus-5-5 (repeatable)')
        parser.add_argument('--force', action='store_true',
                            help='evaluate again results that already have an evaluation')
        parser.add_argument('--no-judge', action='store_true',
                            help='run only the automatic checks; rules they do not settle stay unknown')
        parser.add_argument('--screenshots-only', action='store_true',
                            help='only save each result\'s start-screen screenshot: no judge, no evaluation.toml')
        parser.add_argument('--no-browser', action='store_true',
                            help='skip the browser checks (smoke test, play-tests, screenshot) on purpose')
        parser.add_argument('--judge-model', default=judge.JUDGE_MODEL,
                            help=f'model for the AI judge (default: {judge.JUDGE_MODEL})')
        parser.add_argument('--judge-timeout', type=float, default=judge.JUDGE_TIMEOUT_MINUTES,
                            help=f'minutes before a judge run is stopped (default: {judge.JUDGE_TIMEOUT_MINUTES})')
        parser.add_argument('--claude-bin', default=os.environ.get('GAMES_CLAUDE_BIN', 'claude'),
                            help='claude executable (default: claude, or $GAMES_CLAUDE_BIN)')
        parser.add_argument('--logs-dir', default=str(LOGS_DIR), help='where judge logs go')

    def handle(self, *args, game, only, force, no_judge, screenshots_only, no_browser, judge_model, judge_timeout,
               claude_bin, logs_dir, **options):
        game_obj = library.get_game(game) if library.is_slug(game) else None
        if game_obj is None:
            raise CommandError(f'no game "{game}" with a game.toml and prompt.md')
        results = game_obj.results
        if only:
            labels = {f'{r.vendor}/{r.slug}': r for r in results}
            unknown = sorted(set(only) - set(labels))
            if unknown:
                raise CommandError(f'--only: no result {", ".join(unknown)}')
            results = [labels[label] for label in only]
        if not results:
            raise CommandError('no results to evaluate')
        if screenshots_only and no_browser:
            raise CommandError('--screenshots-only needs the browser; leave out --no-browser')
        if not no_browser and any(r.has_game for r in results):
            self.ensure_browser()
        if screenshots_only:
            return self.screenshots(results, force=force)

        if not game_obj.rules_total:
            raise CommandError(f'{game_obj.path / "game.toml"} needs rules_total')
        try:
            evaluation.check_play_tests(game_obj.path, game_obj.play_tests)
            rule_map = evaluation.load_rule_map(game_obj.path, game_obj.rules_total)
        except evaluation.EvaluationConfigError as exc:
            raise CommandError(str(exc)) from exc

        repo_root = Path(settings.BASE_DIR).resolve().parent.parent
        judge_version = None if no_judge else runner.claude_version(claude_bin)
        failures, hints = 0, set()
        for result in results:
            label = f'{result.vendor}/{result.slug}'
            if result.prompt_version is not None and result.prompt_version != game_obj.prompt_version:
                self.stdout.write(f'  skipped  {label:40} made with prompt v{result.prompt_version}, '
                                  f'the current prompt is v{game_obj.prompt_version}')
                continue
            if not force and evaluation.is_evaluated(result.path, game_obj.prompt_version):
                self.stdout.write(f'  skipped  {label:40} already evaluated')
                continue
            self.stdout.write(f'Evaluating {label}...')
            ev, error = self.evaluate(
                game_obj, result, rule_map, no_judge=no_judge, no_browser=no_browser, judge_model=judge_model,
                judge_timeout=judge_timeout, judge_version=judge_version, claude_bin=claude_bin,
                logs_dir=logs_dir, repo_root=repo_root, hints=hints)
            if error:
                failures += 1
                self.stdout.write(self.style.ERROR(f'  failed   {label:40} {error}'))
                continue
            evaluation.write_evaluation(result.path, ev)
            cost = f', judge ${ev.judge_cost_usd:.2f}' if ev.judge_cost_usd is not None else ''
            unknown = sum(1 for v in ev.verdicts if v.passed is None)
            self.stdout.write(
                f'  done     {label:40} {ev.rules_met}/{ev.rules_total} rules'
                + (f' ({unknown} unknown)' if unknown else '')
                + f', outcome {ev.outcome or "-"}{cost}')

        for hint in sorted(hints):
            self.stdout.write(self.style.WARNING(f'Browser checks skipped: {hint}'))
        if failures:
            raise CommandError(f'{failures} result(s) could not be evaluated; see the messages above')

    def screenshots(self, results, *, force):
        """Save screenshot.png for each result with a game, without evaluating it."""
        failures = 0
        for result in results:
            label = f'{result.vendor}/{result.slug}'
            if not result.has_game:
                self.stdout.write(f'  skipped  {label:40} no game file (failed run)')
                continue
            if not force and (result.path / SCREENSHOT_FILE).exists():
                self.stdout.write(f'  skipped  {label:40} already has a screenshot')
                continue
            with tempfile.TemporaryDirectory(prefix='game-shot-') as shots_dir:
                shot, problem = browser_checks.capture_cover(
                    result.game_file.read_bytes(), Path(shots_dir) / SCREENSHOT_FILE)
                if problem == browser_checks.INSTALL_HINT:
                    raise CommandError(f'the browser is not available; {browser_checks.INSTALL_HINT}')
                if shot is None:
                    failures += 1
                    self.stdout.write(self.style.ERROR(f'  failed   {label:40} {problem}'))
                    continue
                save_screenshot(shot, result.path)
            self.stdout.write(f'  done     {label:40} {SCREENSHOT_FILE}')
        if failures:
            raise CommandError(f'{failures} screenshot(s) could not be taken; see the messages above')

    def ensure_browser(self):
        """Stop with the install commands unless the browser starts (installing Chromium once)."""
        def announce():
            self.stdout.write('Chromium for the browser checks is missing; installing it (one time on this machine)...')
            self.stdout.flush()
        problem = browser_checks.ensure_browser(on_install=announce)
        if problem:
            raise CommandError(f'{problem}. Or pass --no-browser to evaluate without the browser checks.')

    def evaluate(self, game, result, rule_map, *, no_judge, no_browser, judge_model, judge_timeout, judge_version,
                 claude_bin, logs_dir, repo_root, hints):
        """(Evaluation, None) or (None, error message)."""
        base = dict(prompt_version=game.prompt_version, rules_total=game.rules_total)
        if result.failure:
            verdicts = evaluation.failure_verdicts(game.rules_total, result.failure, result.failure_detail)
            return evaluation.Evaluation(verdicts=verdicts, outcome='broken', **base), None

        html = result.game_file.read_bytes()
        checks = evaluation.static_checks(html.decode('utf-8', 'replace'))
        with tempfile.TemporaryDirectory(prefix='game-eval-') as shots_dir:
            if no_browser:
                report = browser_checks.skipped_report(game.play_tests, 'skipped with --no-browser')
            else:
                report = browser_checks.run_browser_checks(html, shots_dir, play_tests=game.play_tests)
            if report.hint:
                hints.add(report.hint)
            if report.cover_shot:
                save_screenshot(report.cover_shot, result.path)
            checks += report.checks
            by_id = {c.id: c for c in checks}
            judged, judge_fields = None, {}
            if not no_judge:
                log_path = runner.log_file_path(logs_dir, game.path, f'judge-{result.vendor}-{result.slug}')
                outcome = judge.run_judge(
                    prompt=game.prompt, html=html, screenshots=report.screenshots, checks=checks,
                    rule_map=rule_map, rules_total=game.rules_total, log_path=log_path,
                    repo_root=repo_root, executable=claude_bin, model=judge_model,
                    timeout_minutes=judge_timeout)
                if outcome.error:
                    detail = f'{outcome.error} (log: {outcome.log_path})'
                    if outcome.workdir:
                        detail += f' (folder kept: {outcome.workdir})'
                    return None, detail
                judged = outcome.verdicts
                judge_fields = {
                    'judge_model': judge_model,
                    'judge_runner_version': judge_version,
                    'judge_cost_usd': outcome.stats.get('cost_usd'),
                    'judge_log': str(outcome.log_path),
                }
        verdicts = evaluation.merge(game.rules_total, rule_map, by_id, judged)
        return evaluation.Evaluation(verdicts=verdicts, outcome=evaluation.automatic_outcome(by_id),
                                     checks=checks, metrics=report.metrics, **base, **judge_fields), None
