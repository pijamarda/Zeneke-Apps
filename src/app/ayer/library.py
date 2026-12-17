"""Read the Ayer daily illustrated news archive from settings.AYER_LIBRARY_DIR.

Layout:
    <YYYY>/<MM>/<DD>/image.webp (preferred) or image.png
    <YYYY>/<MM>/<DD>/meta.toml

Each folder date represents the calendar date of the events depicted in that
edition. Folders missing an image, missing meta.toml, or holding invalid TOML
are ignored. Nothing here is cached: the folder is small and read on demand.
"""
import calendar
import datetime
import logging
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings

logger = logging.getLogger(__name__)

YEAR_RE = re.compile(r'^\d{4}$')
TWO_DIGIT_RE = re.compile(r'^\d{2}$')

IMAGE_FILES = (
    ('image.webp', 'image/webp'),
    ('image.png', 'image/png'),
)  # first valid in-library file wins

ENGLISH_MONTHS = (
    '',
    'January',
    'February',
    'March',
    'April',
    'May',
    'June',
    'July',
    'August',
    'September',
    'October',
    'November',
    'December',
)


@dataclass
class Story:
    headline: str
    summary: str
    visual: str = ''
    source_name: str = ''
    source_url: str = ''


@dataclass
class Edition:
    date: datetime.date
    path: Path
    title: str
    image_file: Path
    image_content_type: str
    stories: list[Story] = field(default_factory=list)
    image_prompt: str = ''
    generated_at: str = ''
    image_model: str = ''
    image_style: str = ''
    agent_model: str = ''
    image_aspect_ratio: str = ''
    duration_seconds: int | None = None
    cost_usd: float | None = None
    cost_is_estimate: bool = False
    tokens: int | None = None
    tokens_is_estimate: bool = False

    @property
    def year_str(self):
        return f'{self.date.year:04d}'

    @property
    def month_str(self):
        return f'{self.date.month:02d}'

    @property
    def day_str(self):
        return f'{self.date.day:02d}'

    @property
    def iso_date(self):
        return self.date.isoformat()

    @property
    def month_name(self):
        return month_name(self.date.month)

    @property
    def date_label(self):
        return f'{self.month_name} {self.date.day}, {self.date.year}'

    @property
    def short_date_label(self):
        return f'{self.month_name[:3]} {self.date.day}, {self.date.year}'

    @property
    def image_version(self):
        """Changes when the image file changes so caches do not keep an old copy."""
        try:
            return int(self.image_file.stat().st_mtime)
        except OSError:
            return None

    @property
    def duration_label(self):
        if self.duration_seconds is None:
            return ''
        minutes, seconds = divmod(self.duration_seconds, 60)
        return f'{minutes} min {seconds} s' if minutes else f'{seconds} s'

    @property
    def cost_label(self):
        label = format_cost(self.cost_usd)
        return f'~{label}' if label and self.cost_is_estimate else label

    @property
    def tokens_label(self):
        if self.tokens is None:
            return ''
        formatted = f'{self.tokens:,}'
        return f'~{formatted}' if self.tokens_is_estimate else formatted


@dataclass
class MonthGroup:
    year: int
    month: int
    editions: list[Edition]

    @property
    def year_str(self):
        return f'{self.year:04d}'

    @property
    def month_str(self):
        return f'{self.month:02d}'

    @property
    def name(self):
        return month_name(self.month)


@dataclass
class YearGroup:
    year: int
    months: list[MonthGroup]

    @property
    def year_str(self):
        return f'{self.year:04d}'

    @property
    def edition_count(self):
        return sum(len(month.editions) for month in self.months)


def month_name(month):
    if 1 <= month <= 12:
        return ENGLISH_MONTHS[month]
    return calendar.month_name[month] if 0 <= month <= 12 else ''


def library_root():
    return Path(settings.AYER_LIBRARY_DIR).resolve()


def _inside(root, path):
    """True when path, with symlinks resolved, stays inside the library root."""
    try:
        return path.resolve().is_relative_to(root)
    except OSError:
        return False


def parse_year(year):
    if not isinstance(year, str) or not YEAR_RE.match(year):
        return None
    value = int(year)
    return value if 1 <= value <= 9999 else None


def parse_year_month(year, month):
    year_num = parse_year(year)
    if year_num is None or not isinstance(month, str) or not TWO_DIGIT_RE.match(month):
        return None
    month_num = int(month)
    if not (1 <= month_num <= 12):
        return None
    return year_num, month_num


def parse_date_parts(year, month, day):
    ym = parse_year_month(year, month)
    if ym is None or not isinstance(day, str) or not TWO_DIGIT_RE.match(day):
        return None
    try:
        return datetime.date(ym[0], ym[1], int(day))
    except ValueError:
        return None


def sanitize_url(value):
    """Allow only http/https URLs with a host; anything else becomes ''."""
    if not isinstance(value, str):
        return ''
    text = value.strip()
    if not text:
        return ''
    try:
        parts = urlsplit(text)
    except ValueError:
        return ''
    if parts.scheme.lower() not in ('http', 'https') or not parts.netloc:
        return ''
    return text


def format_cost(value):
    """'$0.06', '<$0.01' or '' for no value."""
    if value is None:
        return ''
    if value < 0.01:
        return '<$0.01'
    return f'${value:.2f}'


def _str_or(value, default=''):
    return value.strip() if isinstance(value, str) and value.strip() else default


def _nonneg_int_or_none(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _cost_or_none(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return None
    return float(value)


def _find_image(root, edition_dir):
    for filename, content_type in IMAGE_FILES:
        candidate = edition_dir / filename
        if candidate.is_file() and _inside(root, candidate):
            return candidate, content_type
    return None, ''


def _read_meta(root, edition_dir):
    meta_file = edition_dir / 'meta.toml'
    if not meta_file.is_file() or not _inside(root, meta_file):
        return None
    try:
        with meta_file.open('rb') as fh:
            data = tomllib.load(fh)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        logger.warning('ayer: ignoring unreadable %s: %s', meta_file, exc)
        return None
    return data if isinstance(data, dict) else None


def _parse_stories(raw_stories):
    if not isinstance(raw_stories, list):
        return []
    stories = []
    for entry in raw_stories:
        if not isinstance(entry, dict):
            continue
        headline = _str_or(entry.get('headline'))
        summary = _str_or(entry.get('summary'))
        if not headline and not summary:
            continue
        stories.append(
            Story(
                headline=headline,
                summary=summary,
                visual=_str_or(entry.get('visual')),
                source_name=_str_or(entry.get('source_name')),
                source_url=sanitize_url(entry.get('source_url')),
            )
        )
    return stories


def _load_edition(root, edition_dir, edition_date):
    if not edition_dir.is_dir() or not _inside(root, edition_dir):
        return None
    image_file, content_type = _find_image(root, edition_dir)
    if image_file is None:
        return None
    meta = _read_meta(root, edition_dir)
    if meta is None:
        return None

    cost_usd = _cost_or_none(meta.get('cost_usd'))
    cost_is_estimate = False
    if cost_usd is None:
        cost_usd = _cost_or_none(meta.get('cost_usd_estimated'))
        cost_is_estimate = cost_usd is not None

    tokens = _nonneg_int_or_none(meta.get('total_tokens'))
    tokens_is_estimate = False
    if tokens is None:
        tokens = _nonneg_int_or_none(meta.get('tokens_estimated'))
        tokens_is_estimate = tokens is not None

    generated_raw = meta.get('generated_at')
    if isinstance(generated_raw, (datetime.datetime, datetime.date)):
        generated_at = generated_raw.isoformat()
    else:
        generated_at = _str_or(generated_raw)

    raw_prompt = meta.get('image_prompt')
    image_prompt = raw_prompt.strip() if isinstance(raw_prompt, str) and raw_prompt.strip() else ''

    default_title = f'{month_name(edition_date.month)} {edition_date.day}, {edition_date.year}'
    return Edition(
        date=edition_date,
        path=edition_dir,
        title=_str_or(meta.get('title'), default_title),
        image_file=image_file,
        image_content_type=content_type,
        stories=_parse_stories(meta.get('story')),
        image_prompt=image_prompt,
        generated_at=generated_at,
        image_model=_str_or(meta.get('image_model')),
        image_style=_str_or(meta.get('image_style')),
        agent_model=_str_or(meta.get('agent_model')),
        image_aspect_ratio=_str_or(meta.get('image_aspect_ratio')),
        duration_seconds=_nonneg_int_or_none(meta.get('duration_seconds')),
        cost_usd=cost_usd,
        cost_is_estimate=cost_is_estimate,
        tokens=tokens,
        tokens_is_estimate=tokens_is_estimate,
    )


def _matching_subdirs(root, parent, pattern):
    try:
        entries = sorted(parent.iterdir())
    except OSError:
        return []
    return [
        entry
        for entry in entries
        if pattern.match(entry.name) and entry.is_dir() and _inside(root, entry)
    ]


def list_editions():
    """All valid editions in the library, newest first."""
    root = library_root()
    editions = []
    for year_dir in _matching_subdirs(root, root, YEAR_RE):
        for month_dir in _matching_subdirs(root, year_dir, TWO_DIGIT_RE):
            for day_dir in _matching_subdirs(root, month_dir, TWO_DIGIT_RE):
                edition_date = parse_date_parts(year_dir.name, month_dir.name, day_dir.name)
                if edition_date is None:
                    continue
                edition = _load_edition(root, day_dir, edition_date)
                if edition is not None:
                    editions.append(edition)
    editions.sort(key=lambda e: e.date, reverse=True)
    return editions


def get_edition(year, month, day):
    edition_date = parse_date_parts(year, month, day)
    if edition_date is None:
        return None
    root = library_root()
    edition_dir = root / year / month / day
    return _load_edition(root, edition_dir, edition_date)


def editions_for_year(year):
    year_num = parse_year(year)
    if year_num is None:
        return []
    return [e for e in list_editions() if e.date.year == year_num]


def editions_for_month(year, month):
    ym = parse_year_month(year, month)
    if ym is None:
        return []
    year_num, month_num = ym
    return [e for e in list_editions() if e.date.year == year_num and e.date.month == month_num]


def adjacent_editions(target_date, editions=None):
    """Return (previous_older, next_newer) around target_date."""
    ordered = list_editions() if editions is None else editions
    # ordered is newest-first
    prev_edition = None
    next_edition = None
    for edition in ordered:
        if edition.date > target_date:
            next_edition = edition
        elif edition.date < target_date:
            prev_edition = edition
            break
    return prev_edition, next_edition


def group_by_year_month(editions):
    """Group newest-first editions into YearGroup -> MonthGroup trees."""
    years = {}
    for edition in editions:
        y_months = years.setdefault(edition.date.year, {})
        y_months.setdefault(edition.date.month, []).append(edition)
    result = []
    for year in sorted(years.keys(), reverse=True):
        months = [
            MonthGroup(year=year, month=month, editions=years[year][month])
            for month in sorted(years[year].keys(), reverse=True)
        ]
        result.append(YearGroup(year=year, months=months))
    return result


def validate_edition_dir(root, edition_dir, expected_date):
    """Return a list of human-readable validation error strings (empty if valid)."""
    errors = []
    rel = f'{expected_date.year:04d}/{expected_date.month:02d}/{expected_date.day:02d}'

    if not edition_dir.is_dir():
        return [f'{rel}: edition folder does not exist']
    if not _inside(root, edition_dir):
        return [f'{rel}: edition folder resolves outside the library root']

    image_file, _ = _find_image(root, edition_dir)
    if image_file is None:
        errors.append(f'{rel}: missing image.webp or image.png inside the library')

    meta_file = edition_dir / 'meta.toml'
    if not meta_file.is_file():
        errors.append(f'{rel}: missing meta.toml')
        return errors
    if not _inside(root, meta_file):
        errors.append(f'{rel}: meta.toml resolves outside the library root')
        return errors

    try:
        with meta_file.open('rb') as fh:
            meta = tomllib.load(fh)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        errors.append(f'{rel}: invalid meta.toml: {exc}')
        return errors

    if not _str_or(meta.get('title')):
        errors.append(f'{rel}: meta.toml requires a non-empty "title"')
    if not _str_or(meta.get('image_prompt')):
        errors.append(f'{rel}: meta.toml requires a non-empty "image_prompt"')

    raw_stories = meta.get('story')
    if not isinstance(raw_stories, list) or not raw_stories:
        errors.append(f'{rel}: meta.toml requires at least one [[story]] entry')
    else:
        for idx, entry in enumerate(raw_stories, start=1):
            if not isinstance(entry, dict):
                errors.append(f'{rel}: story #{idx} must be a TOML table')
                continue
            if not _str_or(entry.get('headline')):
                errors.append(f'{rel}: story #{idx} requires a non-empty "headline"')
            if not _str_or(entry.get('summary')):
                errors.append(f'{rel}: story #{idx} requires a non-empty "summary"')
            raw_url = entry.get('source_url')
            if raw_url is not None and isinstance(raw_url, str) and raw_url.strip():
                if not sanitize_url(raw_url):
                    errors.append(
                        f'{rel}: story #{idx} source_url must be a valid http:// or https:// URL'
                    )
            elif raw_url is not None and not isinstance(raw_url, str):
                errors.append(f'{rel}: story #{idx} source_url must be a string')

    if 'image_style' in meta:
        val = meta['image_style']
        if not isinstance(val, str) or not val.strip():
            errors.append(f'{rel}: "image_style" must be a non-empty string')

    for int_field in ('duration_seconds', 'total_tokens', 'tokens_estimated'):
        if int_field in meta:
            val = meta[int_field]
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                errors.append(f'{rel}: "{int_field}" must be a non-negative integer')

    for cost_field in ('cost_usd', 'cost_usd_estimated'):
        if cost_field in meta:
            val = meta[cost_field]
            if isinstance(val, bool) or not isinstance(val, (int, float)) or val < 0:
                errors.append(f'{rel}: "{cost_field}" must be a non-negative number')

    return errors
