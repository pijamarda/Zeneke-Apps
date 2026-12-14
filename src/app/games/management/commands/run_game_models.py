"""Run a game's prompt against the models in its runs.toml and save the results.

    python manage.py run_game_models arkanoid --list
    python manage.py run_game_models arkanoid --batch b1
    python manage.py run_game_models arkanoid --only opus-5.5 --force

Runs on the owner's machine, with the runner CLIs it uses (claude, agy) installed
and signed in.
See games/library/README.md.
"""
import os
import tomllib
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from games import library, runner

LOGS_DIR = Path(__file__).resolve().parents[2] / 'run-logs'


class Command(BaseCommand):
    help = "Run a game's prompt against the models listed in its runs.toml."

    def add_arguments(self, parser):
        parser.add_argument('game', help='game folder name, e.g. arkanoid')
        parser.add_argument('--batch', help='only runs with this batch label')
        parser.add_argument('--only', action='append', metavar='SLUG',
                            help='only this model slug (repeatable)')
        parser.add_argument('--force', action='store_true',
                            help='run again even if the model already has a result')
        parser.add_argument('--list', action='store_true',
                            help='show the selected runs and stop')
        parser.add_argument('--claude-bin', default=os.environ.get('GAMES_CLAUDE_BIN', 'claude'),
                            help='claude executable (default: claude, or $GAMES_CLAUDE_BIN)')
        parser.add_argument('--agy-bin', default=os.environ.get('GAMES_AGY_BIN', 'agy'),
                            help='Antigravity CLI executable (default: agy, or $GAMES_AGY_BIN)')
        parser.add_argument('--logs-dir', default=str(LOGS_DIR), help='where run logs go')

    def handle(self, *args, game, batch, only, force, list, claude_bin, agy_bin, logs_dir, **options):
        game_dir, prompt, prompt_version = self.load_game(game)
        try:
            runs = runner.select_runs(runner.load_runs(game_dir), batch=batch, only=only)
        except runner.ConfigError as exc:
            raise CommandError(str(exc)) from exc
        if not runs:
            raise CommandError('no runs match the selection')

        if list:
            for run in runs:
                failure = run.failure_record(game_dir)
                if run.has_game(game_dir):
                    state = 'has result'
                elif failure:
                    state = f'broken ({failure})'
                else:
                    state = 'to run'
                if force and run.has_result(game_dir):
                    state += ', will rerun'
                self.stdout.write(f'{run.label:30} {run.model:28} {run.batch or "-":6} {state}')
            return

        executables = {'claude': claude_bin, 'agy': agy_bin}
        versions = {}
        repo_root = Path(settings.BASE_DIR).resolve().parent.parent
        outcomes, stopped = [], False
        for run in runs:
            if stopped:
                outcomes.append(runner.Outcome(run, 'not run'))
                continue
            if run.has_result(game_dir) and not force:
                why = 'already has a result' if run.has_game(game_dir) else 'already recorded as broken'
                outcomes.append(runner.Outcome(run, runner.SKIPPED, why))
                continue
            executable = executables[run.runner]
            if run.runner not in versions:
                versions[run.runner] = runner.RUNNERS[run.runner]['version'](executable)
                preflight = runner.RUNNERS[run.runner]['preflight']
                for warning in preflight() if preflight else []:
                    self.stdout.write(self.style.WARNING(f'warning: {warning}'))
            self.stdout.write(f'Running {run.label} ({run.model})...')
            try:
                outcome = runner.execute(
                    run, game_dir=game_dir, prompt=prompt, prompt_version=prompt_version,
                    logs_dir=logs_dir, repo_root=repo_root, executable=executable,
                    runner_version=versions[run.runner],
                )
            except runner.ConfigError as exc:
                raise CommandError(str(exc)) from exc
            for warning in outcome.warnings:
                self.stdout.write(self.style.WARNING(f'  warning: {warning}'))
            self.stdout.write(f'  {outcome.status}' + (f': {outcome.message}' if outcome.message else ''))
            outcomes.append(outcome)
            stopped = outcome.stop_batch

        self.print_summary(outcomes, stopped)
        # A model that failed on its own (broken) is a result, not an error.
        failed = [o for o in outcomes if o.status in (runner.FAILED, runner.CONTAMINATED)]
        if failed:
            raise CommandError(f'{len(failed)} run(s) failed for a reason other than the model')

    def load_game(self, slug):
        if not library.is_slug(slug):
            raise CommandError(f'"{slug}" is not a valid game name')
        game_dir = library.library_root() / slug
        prompt_file = game_dir / 'prompt.md'
        if not prompt_file.is_file():
            raise CommandError(f'{prompt_file} not found')
        if not (game_dir / 'runs.toml').is_file():
            raise CommandError(f'{game_dir / "runs.toml"} not found')
        prompt = prompt_file.read_text(encoding='utf-8')
        try:
            with (game_dir / 'game.toml').open('rb') as fh:
                info = tomllib.load(fh)
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise CommandError(f'{game_dir / "game.toml"} cannot be read: {exc}') from exc
        version = info.get('prompt_version')
        return game_dir, prompt, version if isinstance(version, int) else None

    def print_summary(self, outcomes, stopped):
        self.stdout.write('')
        self.stdout.write('Summary')
        for o in outcomes:
            line = f'  {o.status:12} {o.run.label}'
            if o.status == runner.SAVED:
                line += f'  {o.stats.get("api_seconds")}s API, {o.stats.get("output_tokens")} output tokens'
            elif o.status == runner.SKIPPED:
                line += f'  {o.message}'
            elif o.status == runner.BROKEN:
                line += (f'  {o.message}; {o.stats.get("api_seconds")}s API, '
                         f'{o.stats.get("output_tokens")} output tokens')
                if o.recorded:
                    line += '; recorded in meta.toml'
                if o.log_path:
                    line += f'\n{"":16}log: {o.log_path}'
            elif o.status in (runner.FAILED, runner.CONTAMINATED):
                line += f'  {o.message}'
                if o.log_path:
                    line += f'\n{"":16}log: {o.log_path}'
                if o.workdir:
                    line += f'\n{"":16}folder kept: {o.workdir}'
            self.stdout.write(line)
        if stopped:
            self.stdout.write(
                'The batch stopped early. Fix the cause and run the same command again: '
                'models that already have a result, or a recorded failure, are skipped.'
            )
