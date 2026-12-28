"""Read the games gallery from its content folder (settings.GAMES_LIBRARY_DIR).

Layout:
    <game>/game.toml, <game>/prompt.md
    <game>/<vendor>/<model>/index.html, optional <game>/<vendor>/<model>/meta.toml
    and evaluation.toml (written by evaluate_game_results)
    optional pictures: cover.png (made by hand) wins over screenshot.png (written
    by evaluate_game_results)

A model folder without index.html is listed only when its meta.toml records a
failed run (a `failure` field): the model ran but produced no game.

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

PICTURE_FILES = ('cover.png', 'screenshot.png')  # first one present wins
DEFAULT_PLAY_TESTS = 'gamestate'  # game.toml play_tests when it names none

FAILURE_LABELS = {
    'output_limit': 'Agotó su límite de tokens de salida sin terminar el juego.',
    'timeout': 'Superó el tiempo máximo sin terminar el juego.',
    'no_html': 'Terminó sin entregar ningún HTML.',
}


@dataclass
class FailedRule:
    number: int
    evidence: str = ''
    source: str = ''


@dataclass
class ResultMetric:
    """A score from evaluation.toml's [[metric]], e.g. Autopilot 7/10."""
    id: str
    label: str
    value: int
    total: int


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
    # A failed run recorded by run_game_models: there is no game file.
    failure: str = ''
    failure_detail: str = ''
    # Measurements written by run_game_models; missing for results added by hand.
    cost_usd: float | None = None
    cost_is_estimate: bool = False  # from cost_usd_estimated, for runs made before the command
    output_tokens: int | None = None
    api_seconds: int | None = None
    # From evaluation.toml, used where meta.toml gives no value.
    outcome_is_auto: bool = False
    rules_met_is_auto: bool = False
    failed_rules: list = field(default_factory=list)  # [FailedRule]
    metrics: list = field(default_factory=list)  # [ResultMetric], always automatic
    judge_cost_usd: float | None = None
    picture_file: Path | None = None  # cover.png or screenshot.png

    @property
    def picture_version(self):
        """Changes when the picture does, so caches don't keep an old one."""
        try:
            return int(self.picture_file.stat().st_mtime) if self.picture_file else None
        except OSError:
            return None

    @property
    def has_game(self):
        return not self.failure

    @property
    def cost_label(self):
        label = format_cost(self.cost_usd)
        return f'~{label}' if label and self.cost_is_estimate else label

    @property
    def judge_cost_label(self):
        return format_cost(self.judge_cost_usd)

    @property
    def time_label(self):
        if self.api_seconds is None:
            return ''
        minutes, seconds = divmod(self.api_seconds, 60)
        return f'{minutes} min {seconds} s' if minutes else f'{seconds} s'

    @property
    def failure_label(self):
        return FAILURE_LABELS.get(self.failure, self.failure)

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
    play_tests: str = DEFAULT_PLAY_TESTS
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


def format_cost(value):
    """'$0.15', '<$0.01' or '' for no value. The cost is what the API would charge."""
    if value is None:
        return ''
    if value < 0.01:
        return '<$0.01'
    return f'${value:.2f}'


def _cost_or_none(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return None
    return float(value)


def _date_or_none(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    return None


def _read_evaluation(model_dir, prompt_version):
    """(outcome, rules_met, failed_rules, judge_cost_usd, metrics) from evaluation.toml, or None.

    An unreadable file, one with the wrong shape, or one made for another
    prompt version than the result's is ignored (and logged when broken).
    """
    path = model_dir / 'evaluation.toml'
    if not path.is_file():
        return None
    data = _read_toml(path)
    if not data:
        return None
    rules = data.get('rule', [])
    if not isinstance(rules, list) or not all(isinstance(r, dict) for r in rules):
        logger.warning('games: ignoring %s: [[rule]] entries are malformed', path)
        return None
    evaluated_version = _int_or_none(data.get('prompt_version'))
    if prompt_version is not None and evaluated_version is not None and evaluated_version != prompt_version:
        return None
    outcome = data.get('outcome')
    # A partial evaluation (rules left undecided, e.g. without the judge) gives no score.
    unknown = _int_or_none(data.get('rules_unknown')) or 0
    rules_met = _int_or_none(data.get('rules_met')) if unknown == 0 else None
    failed = [
        FailedRule(r['number'], _str_or(r.get('evidence'), ''), _str_or(r.get('source'), ''))
        for r in rules
        if r.get('pass') is False and _int_or_none(r.get('number')) is not None
    ]
    failed.sort(key=lambda r: r.number)
    return (outcome if outcome in OUTCOME_LABELS else None, rules_met, failed,
            _cost_or_none(data.get('judge_cost_usd')), _metrics(path, data.get('metric', [])))


def _metrics(path, entries):
    """[ResultMetric] from [[metric]] entries; a broken entry is skipped and logged."""
    if not isinstance(entries, list):
        logger.warning('games: ignoring the metrics in %s: [[metric]] entries are malformed', path)
        return []
    metrics = []
    for entry in entries:
        value = _int_or_none(entry.get('value')) if isinstance(entry, dict) else None
        total = _int_or_none(entry.get('total')) if isinstance(entry, dict) else None
        label = _str_or(entry.get('label'), '') if isinstance(entry, dict) else ''
        metric_id = _str_or(entry.get('id'), '') if isinstance(entry, dict) else ''
        if not (metric_id and label and value is not None and total and 0 <= value <= total):
            logger.warning('games: ignoring a malformed [[metric]] in %s: %r', path, entry)
            continue
        metrics.append(ResultMetric(metric_id, label, value, total))
    return metrics


def _load_result(root, game, vendor_dir, model_dir):
    game_file = model_dir / 'index.html'
    meta_file = model_dir / 'meta.toml'
    has_game = game_file.is_file() and _inside(root, game_file)
    meta = _read_toml(meta_file) if _inside(root, meta_file) else {}
    failure = '' if has_game else _str_or(meta.get('failure'), '')
    if not has_game and not failure:
        return None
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
        failure=failure,
        failure_detail=_str_or(meta.get('failure_detail'), '') if failure else '',
        cost_usd=_cost_or_none(meta.get('cost_usd')),
        output_tokens=_int_or_none(meta.get('output_tokens')),
        api_seconds=_int_or_none(meta.get('api_seconds')),
    )
    if result.cost_usd is None:
        result.cost_usd = _cost_or_none(meta.get('cost_usd_estimated'))
        result.cost_is_estimate = result.cost_usd is not None
    evaluation = _read_evaluation(model_dir, result.prompt_version) if _inside(root, model_dir / 'evaluation.toml') else None
    if evaluation:
        auto_outcome, auto_rules_met, result.failed_rules, result.judge_cost_usd, result.metrics = evaluation
        if result.outcome == UNKNOWN_OUTCOME and auto_outcome:
            result.outcome, result.outcome_is_auto = auto_outcome, True
        if result.rules_met is None and auto_rules_met is not None:
            result.rules_met, result.rules_met_is_auto = auto_rules_met, True
    result.picture_file = _picture(root, model_dir)
    result.old_prompt = (
        result.prompt_version is not None
        and game.prompt_version is not None
        and result.prompt_version != game.prompt_version
    )
    return result


def _picture(root, model_dir):
    for name in PICTURE_FILES:
        path = model_dir / name
        if path.is_file() and _inside(root, path):
            return path
    return None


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
        play_tests=_str_or(info.get('play_tests'), DEFAULT_PLAY_TESTS),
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
