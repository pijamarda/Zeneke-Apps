import datetime

from django.core.management.base import BaseCommand, CommandError

from ayer import library


class Command(BaseCommand):
    help = 'Validate Ayer daily editions in settings.AYER_LIBRARY_DIR.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--date',
            dest='date',
            help='Validate only a single edition date (YYYY-MM-DD).',
        )

    def handle(self, *args, **options):
        root = library.library_root()
        target_date_str = options.get('date')

        if target_date_str:
            try:
                target_date = datetime.date.fromisoformat(target_date_str)
            except ValueError as exc:
                raise CommandError(
                    f'Invalid --date value "{target_date_str}" (expected YYYY-MM-DD).'
                ) from exc
            edition_dir = (
                root
                / f'{target_date.year:04d}'
                / f'{target_date.month:02d}'
                / f'{target_date.day:02d}'
            )
            errors = library.validate_edition_dir(root, edition_dir, target_date)
            if errors:
                raise CommandError('\n'.join(errors))
            self.stdout.write(self.style.SUCCESS(f'Ayer edition {target_date.isoformat()} is valid.'))
            return

        # Validate every leaf day directory found under the library root.
        checked = 0
        all_errors = []
        if root.is_dir():
            for year_dir in sorted(root.iterdir()):
                if not year_dir.is_dir() or year_dir.name.startswith('.'):
                    continue
                if not library.YEAR_RE.match(year_dir.name):
                    all_errors.append(f'{year_dir.name}: invalid year folder name (expected YYYY)')
                    continue
                for month_dir in sorted(year_dir.iterdir()):
                    if not month_dir.is_dir() or month_dir.name.startswith('.'):
                        continue
                    if not library.TWO_DIGIT_RE.match(month_dir.name):
                        all_errors.append(
                            f'{year_dir.name}/{month_dir.name}: invalid month folder name (expected MM)'
                        )
                        continue
                    for day_dir in sorted(month_dir.iterdir()):
                        if not day_dir.is_dir() or day_dir.name.startswith('.'):
                            continue
                        edition_date = library.parse_date_parts(
                            year_dir.name, month_dir.name, day_dir.name
                        )
                        if edition_date is None:
                            all_errors.append(
                                f'{year_dir.name}/{month_dir.name}/{day_dir.name}: invalid calendar date'
                            )
                            continue
                        checked += 1
                        all_errors.extend(library.validate_edition_dir(root, day_dir, edition_date))

        if all_errors:
            raise CommandError('\n'.join(all_errors))

        noun = 'edition' if checked == 1 else 'editions'
        self.stdout.write(self.style.SUCCESS(f'Validated {checked} Ayer {noun}: all valid.'))
