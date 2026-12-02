"""Read the games gallery from its content folder (settings.GAMES_LIBRARY_DIR).

Layout:
    <game>/game.toml, <game>/prompt.md
    <game>/<vendor>/<model>/index.html, optional <game>/<vendor>/<model>/meta.toml

Nothing here is cached: the folder is small and read on each request.
"""
import datetime
import logging
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9.-]*$')

VENDOR_NAMES = {
    'anthropic': 'Anthropic',
    'openai': 'OpenAI',
    'google': 'Google',
    'xai': 'xAI',
    'deepseek': 'DeepSeek',
    'mistral': 'Mistral',
}

OUTCOME_LABELS = {
    'first-try': 'A la primera',
    'with-fixes': 'Con arreglos',
    'broken': 'Roto',
}
UNKNOWN_OUTCOME = 'unknown'
UNKNOWN_OUTCOME_LABEL = 'Desconocido'


@dataclass
class Result:
    game_slug: str
    vendor: str
    slug: str
    path: Path
    name: str
    date: datetime.date | None = None
    prompt_version: int | None = None
    outcome: str = UNKNOWN_OUTCOME
    rules_met: int | None = None
    note: str = ''
    old_prompt: bool = False

    @property
    def vendor_name(self):
        return vendor_name(self.vendor)

    @property
    def outcome_label(self):
        return OUTCOME_LABELS.get(self.outcome, UNKNOWN_OUTCOME_LABEL)

    @property
    def game_file(self):
        return self.path / 'index.html'


@dataclass
class VendorGroup:
    slug: str
    name: str
    results: list


@dataclass
class Game:
    slug: str
    path: Path
    name: str
    prompt: str
    prompt_version: int | None = None
    rules_total: int | None = None
    results: list = field(default_factory=list)

    def vendors(self):
        groups = {}
        for result in self.results:
            groups.setdefault(result.vendor, []).append(result)
        return sorted(
            (VendorGroup(slug, vendor_name(slug), results) for slug, results in groups.items()),
            key=lambda group: group.name.lower(),
        )

    def vendor(self, slug):
        return next((group for group in self.vendors() if group.slug == slug), None)

    def result(self, vendor, model):
        return next(
            (r for r in self.results if r.vendor == vendor and r.slug == model), None
        )


def vendor_name(slug):
    return VENDOR_NAMES.get(slug, slug.replace('-', ' ').title())


def is_slug(value):
    return bool(SLUG_RE.match(value))


def library_root():
    return Path(settings.GAMES_LIBRARY_DIR).resolve()


def _inside(root, path):
    """True when path, with symlinks resolved, is inside the library folder."""
    try:
        return path.resolve().is_relative_to(root)
    except OSError:
        return False


def _subfolders(root, folder):
    """Slug-named subfolders of folder that resolve inside the library."""
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return []
    return [
        entry for entry in entries
        if is_slug(entry.name) and entry.is_dir() and _inside(root, entry)
    ]


def _read_toml(path):
    """Parse a TOML file; a missing or broken file counts as empty."""
    if not path.is_file():
        return {}
    try:
        with path.open('rb') as fh:
            return tomllib.load(fh)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        logger.warning('games: ignoring unreadable %s: %s', path, exc)
        return {}


def _int_or_none(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _str_or(value, default):
    return value.strip() if isinstance(value, str) and value.strip() else default


def _date_or_none(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    return None


def _load_result(root, game, vendor_dir, model_dir):
    game_file = model_dir / 'index.html'
    if not game_file.is_file() or not _inside(root, game_file):
        return None
    meta = _read_toml(model_dir / 'meta.toml')
    outcome = meta.get('outcome')
    result = Result(
        game_slug=game.slug,
        vendor=vendor_dir.name,
        slug=model_dir.name,
        path=model_dir,
        name=_str_or(meta.get('name'), model_dir.name),
        date=_date_or_none(meta.get('date')),
        prompt_version=_int_or_none(meta.get('prompt_version')),
        outcome=outcome if outcome in OUTCOME_LABELS else UNKNOWN_OUTCOME,
        rules_met=_int_or_none(meta.get('rules_met')),
        note=_str_or(meta.get('note'), ''),
    )
    result.old_prompt = (
        result.prompt_version is not None
        and game.prompt_version is not None
        and result.prompt_version != game.prompt_version
    )
    return result


def _load_game(root, game_dir):
    info_file, prompt_file = game_dir / 'game.toml', game_dir / 'prompt.md'
    if not (info_file.is_file() and prompt_file.is_file()):
        return None
    if not (_inside(root, info_file) and _inside(root, prompt_file)):
        return None
    try:
        prompt = prompt_file.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as exc:
        logger.warning('games: ignoring unreadable %s: %s', prompt_file, exc)
        return None
    info = _read_toml(info_file)
    game = Game(
        slug=game_dir.name,
        path=game_dir,
        name=_str_or(info.get('name'), game_dir.name),
        prompt=prompt,
        prompt_version=_int_or_none(info.get('prompt_version')),
        rules_total=_int_or_none(info.get('rules_total')),
    )
    for vendor_dir in _subfolders(root, game_dir):
        for model_dir in _subfolders(root, vendor_dir):
            result = _load_result(root, game, vendor_dir, model_dir)
            if result:
                game.results.append(result)
    game.results.sort(key=lambda r: (vendor_name(r.vendor).lower(), r.name.lower()))
    return game


def list_games():
    root = library_root()
    games = (_load_game(root, game_dir) for game_dir in _subfolders(root, root))
    return sorted((g for g in games if g), key=lambda g: g.name.lower())


def get_game(slug):
    if not is_slug(slug):
        return None
    root = library_root()
    game_dir = root / slug
    if not game_dir.is_dir() or not _inside(root, game_dir):
        return None
    return _load_game(root, game_dir)
