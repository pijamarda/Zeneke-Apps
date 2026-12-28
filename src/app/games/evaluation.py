"""Score gallery results against their game's numbered rules, without playing them.

Used by the evaluate_game_results management command, on the owner's machine
only. Each result goes through:

1. static checks on the HTML (this module),
2. a headless-browser smoke test under the gallery's sandbox (browser_checks),
3. play-tests through the game's test hook (browser_checks): the suite that
   game.toml names with play_tests, window.gameState by default,
4. an AI judge for every rule (judge),

then the verdicts are merged and written to <result>/evaluation.toml. meta.toml,
which holds the owner's own notes, is never written.

<game>/checks.toml maps check ids to the rule numbers they cover:

    [rules]
    "static.no_storage" = 2
    "play.pause" = 7

A check that fails always decides its rule. A check that passes decides it only
when it is conclusive both ways (`conclusive_pass`); otherwise the judge does.
"""
import datetime
import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .runner import _toml_value

EVALUATOR_VERSION = 1

PASS, FAIL, SKIP = 'pass', 'fail', 'skip'


class EvaluationConfigError(Exception):
    """checks.toml or the game folder is unusable; nothing should be evaluated."""


# ---------------------------------------------------------------------------
# Check registry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Check:
    id: str
    conclusive_pass: bool  # a pass settles the rule on its own (a fail always does)
    description: str

    @property
    def kind(self):
        return self.id.split('.', 1)[0]


CHECKS = {c.id: c for c in [
    Check('static.no_storage', True, 'no localStorage, sessionStorage, cookies or IndexedDB'),
    Check('static.no_external', True, 'no external resources or network requests'),
    Check('static.web_audio', False, 'uses the Web Audio API'),
    Check('static.canvas', False, 'draws on a canvas'),
    Check('smoke.loads', False, 'loads in the sandbox without uncaught errors or blocked requests'),
    Check('smoke.draws', False, 'the canvas shows more than one colour'),
    Check('smoke.reacts', False, 'the picture changes after start and movement input'),
    Check('play.hook_shape', True, 'window.gameState has every field and allowed value'),
    Check('play.start_to_playing', False, 'screen goes from "start" to "playing" after start input'),
    Check('play.pause', False, 'P pauses and resumes the game'),
    Check('play.moves', False, "the hero's tile changes while a direction is held"),
    Check('play.eats_dots', False, 'dotsLeft goes down while moving'),
    Check('play.enemies_leave_pen', False, 'an enemy leaves the pen'),
    # The "lander" suite (lander_checks.py), driven through window.lander.
    Check('play.lander_hook', True, 'window.lander has every function, and state() every field'),
    Check('play.lander_thrust_key', False, 'holding Up slows the fall'),
    Check('play.lander_physics', True, 'gravity, thrust and rotation match the prompt to 1%'),
    Check('play.lander_fuel', False, 'thrust burns 10 fuel per second and does nothing at 0'),
    Check('play.lander_terrain', False, 'the same seed gives the same terrain, other seeds differ'),
    Check('play.lander_pads', False, '3 flat pads, 20, 35 and 60 m wide, multipliers 5, 3 and 2'),
    Check('play.lander_start', True, 'each round starts where the prompt says'),
    Check('play.lander_landing', True, 'slow level touchdowns on a pad land, the others crash'),
    Check('play.lander_autopilot', True, 'the autopilot lands at least 8 of 10 seeds'),
]}

# Play-test suites a game.toml can name with play_tests (see browser_checks).
PLAY_SUITES = ('gamestate', 'lander')


@dataclass
class Metric:
    """A score a play-test suite measured, e.g. autopilot landings out of 10."""
    id: str
    label: str
    value: int
    total: int


@dataclass
class CheckResult:
    id: str
    status: str  # PASS, FAIL or SKIP
    evidence: str = ''

    def as_dict(self):
        return {'id': self.id, 'status': self.status, 'evidence': self.evidence}


# ---------------------------------------------------------------------------
# Static checks
# ---------------------------------------------------------------------------

STORAGE_RE = re.compile(r'\b(?:localStorage|sessionStorage|indexedDB)\b|\bdocument\s*\.\s*cookie\b')
EXTERNAL_RE = re.compile(
    r'''\b(?:src|href)\s*=\s*["']?\s*(?:https?:)?//'''   # <script src="https://...">
    r'''|@import\b'''
    r'''|url\(\s*["']?\s*(?:https?:)?//'''
    r'''|\bfetch\s*\('''
    r'''|\b(?:XMLHttpRequest|WebSocket|EventSource)\b'''
    r'''|\bnavigator\s*\.\s*sendBeacon\b''',
    re.IGNORECASE,
)
AUDIO_RE = re.compile(r'\b(?:webkit)?AudioContext\b')
CANVAS_RE = re.compile(r'''<canvas\b|createElement\s*\(\s*["']canvas["']''', re.IGNORECASE)
BLOCK_COMMENT_RE = re.compile(r'/\*.*?\*/|<!--.*?-->', re.DOTALL)
LINE_COMMENT_RE = re.compile(r'(?<![:"\'\\])//.*$')
EVIDENCE_WIDTH = 160


def _code_lines(html):
    """The file's lines with comments blanked out, keeping line numbers."""
    without_blocks = BLOCK_COMMENT_RE.sub(lambda m: '\n' * m.group(0).count('\n'), html)
    return [LINE_COMMENT_RE.sub('', line) for line in without_blocks.split('\n')]


def _matches(lines, pattern, limit=3):
    found = []
    for number, line in enumerate(lines, start=1):
        if pattern.search(line):
            found.append(f'line {number}: {line.strip()[:EVIDENCE_WIDTH]}')
            if len(found) == limit:
                break
    return found


def static_checks(html):
    """Static check results for a game's HTML source."""
    lines = _code_lines(html)
    results = []
    for check_id, pattern in (('static.no_storage', STORAGE_RE), ('static.no_external', EXTERNAL_RE)):
        found = _matches(lines, pattern)
        results.append(CheckResult(check_id, FAIL, '; '.join(found)) if found
                       else CheckResult(check_id, PASS, 'not found in the code'))
    for check_id, pattern, missing in (
        ('static.web_audio', AUDIO_RE, 'no AudioContext in the code'),
        ('static.canvas', CANVAS_RE, 'no canvas element in the code'),
    ):
        found = _matches(lines, pattern, limit=1)
        results.append(CheckResult(check_id, PASS, found[0]) if found
                       else CheckResult(check_id, FAIL, missing))
    return results


# ---------------------------------------------------------------------------
# Per-game rule mapping
# ---------------------------------------------------------------------------

def check_play_tests(game_dir, name):
    """Raise EvaluationConfigError unless `name` is a known play-test suite."""
    if name not in PLAY_SUITES:
        raise EvaluationConfigError(
            f'{Path(game_dir) / "game.toml"}: unknown play_tests "{name}" '
            f'(known: {", ".join(PLAY_SUITES)})')


def load_rule_map(game_dir, rules_total):
    """{check id: rule number} from <game_dir>/checks.toml; {} when there is none."""
    path = Path(game_dir) / 'checks.toml'
    if not path.is_file():
        return {}
    try:
        with path.open('rb') as fh:
            data = tomllib.load(fh)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise EvaluationConfigError(f'{path} cannot be read: {exc}') from exc
    rules = data.get('rules', {})
    if not isinstance(rules, dict):
        raise EvaluationConfigError(f'{path}: [rules] must be a table')
    mapping = {}
    for check_id, number in rules.items():
        if check_id not in CHECKS:
            raise EvaluationConfigError(f'{path}: unknown check "{check_id}"')
        if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= rules_total:
            raise EvaluationConfigError(
                f'{path}: "{check_id}" must map to a rule number from 1 to {rules_total}')
        mapping[check_id] = number
    return mapping


# ---------------------------------------------------------------------------
# Merging verdicts
# ---------------------------------------------------------------------------

@dataclass
class RuleVerdict:
    number: int
    passed: bool | None  # None: nothing could decide it (no judge)
    source: str          # static, smoke, play, judge, run or none
    evidence: str = ''


def merge(rules_total, rule_map, checks, judge=None):
    """One RuleVerdict per rule, 1..rules_total.

    checks: {check id: CheckResult}; judge: {rule number: (passed, evidence)} or None.
    """
    verdicts = []
    for number in range(1, rules_total + 1):
        mapped = [checks[cid] for cid, rule in rule_map.items() if rule == number and cid in checks]
        failed = [c for c in mapped if c.status == FAIL]
        settled = [c for c in mapped if c.status == PASS and CHECKS[c.id].conclusive_pass]
        if failed:
            first = failed[0]
            evidence = '; '.join(f'{c.id}: {c.evidence}' for c in failed)
            verdicts.append(RuleVerdict(number, False, CHECKS[first.id].kind, evidence))
        elif settled:
            first = settled[0]
            verdicts.append(RuleVerdict(number, True, CHECKS[first.id].kind, f'{first.id}: {first.evidence}'))
        elif judge is not None and number in judge:
            passed, evidence = judge[number]
            verdicts.append(RuleVerdict(number, passed, 'judge', evidence))
        else:
            verdicts.append(RuleVerdict(number, None, 'none', 'not decided: no judge ran'))
    return verdicts


def failure_verdicts(rules_total, failure, detail):
    """Every rule failed, for a recorded failed run that left no game."""
    evidence = f'the run produced no game ({failure}): {detail}'.strip()
    return [RuleVerdict(n, False, 'run', evidence) for n in range(1, rules_total + 1)]


def automatic_outcome(checks):
    """'broken' if the game did not load or draw, 'first-try' if it did, None if untested."""
    loads, draws = checks.get('smoke.loads'), checks.get('smoke.draws')
    if any(c is not None and c.status == FAIL for c in (loads, draws)):
        return 'broken'
    if loads is not None and loads.status == PASS:
        return 'first-try'
    return None


# ---------------------------------------------------------------------------
# evaluation.toml
# ---------------------------------------------------------------------------

EVALUATION_FILE = 'evaluation.toml'
EVALUATION_HEADER = ('# Written by evaluate_game_results. Values in meta.toml win over these '
                     'in the gallery.')


@dataclass
class Evaluation:
    prompt_version: int | None
    rules_total: int
    verdicts: list
    outcome: str | None = None
    judge_model: str | None = None
    judge_runner_version: str | None = None
    judge_cost_usd: float | None = None
    judge_log: str | None = None
    date: datetime.date | None = None
    checks: list = field(default_factory=list)  # CheckResult, for the record
    metrics: list = field(default_factory=list)  # Metric

    @property
    def rules_met(self):
        return sum(1 for v in self.verdicts if v.passed is True)

    @property
    def rules_unknown(self):
        return sum(1 for v in self.verdicts if v.passed is None)


def format_evaluation(ev):
    header = {
        'evaluator_version': EVALUATOR_VERSION,
        'date': ev.date or datetime.date.today(),
        'prompt_version': ev.prompt_version,
        'judge_model': ev.judge_model,
        'judge_runner_version': ev.judge_runner_version,
        'judge_cost_usd': ev.judge_cost_usd,
        'judge_log': ev.judge_log,
        'rules_total': ev.rules_total,
        'rules_met': ev.rules_met,
        'rules_unknown': ev.rules_unknown,  # >0 without a judge; the gallery then ignores rules_met
        'outcome': ev.outcome,
    }
    lines = [EVALUATION_HEADER]
    lines += [f'{k} = {_toml_value(v)}' for k, v in header.items() if v is not None]
    for v in ev.verdicts:
        lines += ['', '[[rule]]', f'number = {v.number}',
                  f'pass = {_toml_value(v.passed) if v.passed is not None else _toml_value("unknown")}',
                  f'source = {_toml_value(v.source)}', f'evidence = {_toml_value(v.evidence)}']
    for m in ev.metrics:
        lines += ['', '[[metric]]', f'id = {_toml_value(m.id)}', f'label = {_toml_value(m.label)}',
                  f'value = {m.value}', f'total = {m.total}']
    for c in ev.checks:
        lines += ['', '[[check]]', f'id = {_toml_value(c.id)}', f'status = {_toml_value(c.status)}',
                  f'evidence = {_toml_value(c.evidence)}']
    return '\n'.join(lines) + '\n'


def write_evaluation(result_dir, ev):
    """Write <result_dir>/evaluation.toml atomically. meta.toml is not touched."""
    result_dir = Path(result_dir)
    tmp = result_dir / f'.{EVALUATION_FILE}.tmp'
    try:
        tmp.write_text(format_evaluation(ev), encoding='utf-8')
        os.replace(tmp, result_dir / EVALUATION_FILE)
    finally:
        tmp.unlink(missing_ok=True)


def read_evaluation(result_dir):
    """The parsed evaluation.toml, or None when it is missing or unreadable."""
    path = Path(result_dir) / EVALUATION_FILE
    if not path.is_file():
        return None
    try:
        with path.open('rb') as fh:
            return tomllib.load(fh)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None


def is_evaluated(result_dir, prompt_version):
    data = read_evaluation(result_dir)
    return data is not None and data.get('prompt_version') == prompt_version
