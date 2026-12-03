"""Generate gallery results by running a game's prompt against a list of models.

Used by the run_game_models management command, on the owner's machine only.
Each run happens in an empty temp folder outside the repository, with an agent
that may only read, write and edit files there. After the run, its log is
audited; a run that touched anything outside its folder is never saved.

Config: <game>/runs.toml next to prompt.md:

    [defaults]
    runner = "claude"
    vendor = "anthropic"

    [[run]]
    model = "claude-sonnet-5-5"
    slug = "sonnet-5.5"
    name = "Sonnet 5.5"
    batch = "b1"
"""
import datetime
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import library

DEFAULT_MAX_OUTPUT_TOKENS = 64000
DEFAULT_TIMEOUT_MINUTES = 45

RUN_FIELDS = {
    'runner', 'model', 'vendor', 'slug', 'name', 'batch',
    'max_output_tokens', 'timeout_minutes',
}

# Tools the agent may use, and the input keys that hold a path.
ALLOWED_TOOLS = ('Read', 'Write', 'Edit')
PATH_KEYS = ('file_path', 'path', 'notebook_path', 'paths')

SAVE_INSTRUCTION = 'Save the complete game as index.html in the current folder.'

HTML_DOC_RE = re.compile(r'(?:<!doctype\s+html[^>]*>\s*)?<html\b.*?</html\s*>', re.IGNORECASE | re.DOTALL)
BARE_DOCTYPE_RE = re.compile(r'<!doctype\s+html\b', re.IGNORECASE)


class ConfigError(Exception):
    """runs.toml or the game folder is unusable; nothing should run."""


# ---------------------------------------------------------------------------
# Config and selection
# ---------------------------------------------------------------------------

@dataclass
class RunSpec:
    model: str
    slug: str
    vendor: str
    runner: str = 'claude'
    name: str = ''
    batch: str | None = None
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS
    timeout_minutes: int | float = DEFAULT_TIMEOUT_MINUTES

    @property
    def label(self):
        return f'{self.vendor}/{self.slug}'

    def result_dir(self, game_dir):
        return Path(game_dir) / self.vendor / self.slug

    def has_result(self, game_dir):
        return (self.result_dir(game_dir) / 'index.html').is_file()


def load_runs(game_dir):
    """Parse <game_dir>/runs.toml into RunSpecs, or raise ConfigError."""
    path = Path(game_dir) / 'runs.toml'
    if not path.is_file():
        raise ConfigError(f'{path} not found')
    try:
        with path.open('rb') as fh:
            data = tomllib.load(fh)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f'{path} cannot be read: {exc}') from exc

    defaults = data.get('defaults', {})
    entries = data.get('run', [])
    if not isinstance(defaults, dict):
        raise ConfigError('[defaults] must be a table')
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise ConfigError('runs must be [[run]] tables')
    if not entries:
        raise ConfigError(f'{path} lists no [[run]] entries')

    runs, seen = [], set()
    for number, entry in enumerate(entries, start=1):
        merged = {**defaults, **entry}
        where = f'run #{number}'
        unknown = set(merged) - RUN_FIELDS
        if unknown:
            raise ConfigError(f'{where}: unknown field(s) {", ".join(sorted(unknown))}')
        for key in ('model', 'slug', 'vendor'):
            if not isinstance(merged.get(key), str) or not merged[key].strip():
                raise ConfigError(f'{where}: missing "{key}"')
        where = f'run #{number} ({merged["vendor"]}/{merged["slug"]})'
        for key in ('vendor', 'slug'):
            if not library.is_slug(merged[key]):
                raise ConfigError(
                    f'{where}: "{key}" must use lowercase letters, digits, dots and hyphens'
                )
        runner = merged.get('runner', 'claude')
        if runner not in RUNNERS:
            raise ConfigError(f'{where}: unsupported runner "{runner}" (supported: {", ".join(RUNNERS)})')
        for key in ('max_output_tokens', 'timeout_minutes'):
            value = merged.get(key)
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0):
                raise ConfigError(f'{where}: "{key}" must be a positive number')
        if merged.get('batch') is not None and not isinstance(merged['batch'], str):
            raise ConfigError(f'{where}: "batch" must be a string')
        key = (merged['vendor'], merged['slug'])
        if key in seen:
            raise ConfigError(f'{where}: another run already saves to {merged["vendor"]}/{merged["slug"]}')
        seen.add(key)
        runs.append(RunSpec(
            model=merged['model'].strip(),
            slug=merged['slug'],
            vendor=merged['vendor'],
            runner=runner,
            name=(merged.get('name') or '').strip() or merged['slug'],
            batch=merged.get('batch'),
            max_output_tokens=int(merged.get('max_output_tokens') or DEFAULT_MAX_OUTPUT_TOKENS),
            timeout_minutes=merged.get('timeout_minutes') or DEFAULT_TIMEOUT_MINUTES,
        ))
    return runs


def select_runs(runs, batch=None, only=None):
    """Runs matching --batch and --only (both optional)."""
    selected = runs
    if batch is not None:
        selected = [r for r in selected if r.batch == batch]
    if only:
        wanted = set(only)
        unknown = wanted - {r.slug for r in runs}
        if unknown:
            raise ConfigError(f'--only: no run with slug {", ".join(sorted(unknown))}')
        selected = [r for r in selected if r.slug in wanted]
    return selected


# ---------------------------------------------------------------------------
# Claude runner: command line and log parsing
# ---------------------------------------------------------------------------

@dataclass
class ToolCall:
    name: str
    input: dict


@dataclass
class RunLog:
    init: dict | None = None
    tool_calls: list = field(default_factory=list)
    final_text: str = ''
    result: dict | None = None

    @property
    def is_error(self):
        return self.result is None or bool(self.result.get('is_error'))

    @property
    def error_text(self):
        if self.result is None:
            return 'the runner ended without a result'
        return str(self.result.get('result') or self.result.get('subtype') or 'error')

    def stats(self):
        r = self.result or {}
        usage = r.get('usage') or {}
        api_ms = r.get('duration_api_ms')
        return {
            'api_seconds': round(api_ms / 1000) if isinstance(api_ms, (int, float)) else None,
            'output_tokens': usage.get('output_tokens'),
            'turns': r.get('num_turns'),
            'cost_usd': r.get('total_cost_usd'),
            'served_model': self.served_model(),
        }

    def served_model(self):
        usage = (self.result or {}).get('modelUsage') or {}
        if usage:
            def out(item):
                value = item[1] if isinstance(item[1], dict) else {}
                return value.get('outputTokens') or value.get('output_tokens') or 0
            return max(usage.items(), key=out)[0]
        return (self.init or {}).get('model')


def claude_command(run, executable):
    """Argument list and extra environment for one claude run (no shell)."""
    argv = [
        executable, '-p',
        '--model', run.model,
        '--restricted',
        '--tools', ','.join(ALLOWED_TOOLS),
        '--allowedTools', *(f'{tool}(./**)' for tool in ALLOWED_TOOLS),
        '--permission-mode', 'dontAsk',
        '--strict-mcp-config',
        '--disable-slash-commands',
        '--no-session-persistence',
        '--append-system-prompt', SAVE_INSTRUCTION,
        '--output-format', 'stream-json',
        '--verbose',
    ]
    env = {
        'CLAUDE_CODE_MAX_OUTPUT_TOKENS': str(run.max_output_tokens),
        'CLAUDE_CODE_DISABLE_CLAUDE_MDS': '1',
        'CLAUDE_CODE_DISABLE_AUTO_MEMORY': '1',
        'CLAUDE_CODE_DISABLE_ARTIFACT': '1',
    }
    return argv, env


def parse_claude_log(lines):
    """Read stream-json lines into a RunLog. Unparseable lines are skipped."""
    log = RunLog()
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get('type')
        if kind == 'system' and event.get('subtype') == 'init' and log.init is None:
            log.init = event
        elif kind == 'assistant':
            content = (event.get('message') or {}).get('content') or []
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get('type') == 'tool_use':
                    tool_input = block.get('input')
                    log.tool_calls.append(ToolCall(
                        str(block.get('name')), tool_input if isinstance(tool_input, dict) else {}
                    ))
        elif kind == 'result':
            log.result = event
            log.final_text = event.get('result') if isinstance(event.get('result'), str) else ''
    return log


def claude_version(executable):
    try:
        done = subprocess.run([executable, '--version'], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() or None


RUNNERS = {
    'claude': {
        'command': claude_command,
        'parse': parse_claude_log,
        'version': claude_version,
        'default_executable': 'claude',
    },
}


# ---------------------------------------------------------------------------
# Isolation audit
# ---------------------------------------------------------------------------

def _paths_in(tool_input):
    for key in PATH_KEYS:
        value = tool_input.get(key)
        if isinstance(value, str):
            yield value
        elif isinstance(value, list):
            yield from (v for v in value if isinstance(v, str))


def path_inside(workdir, value):
    """True when value, resolved against workdir (with .. and symlinks), stays inside it."""
    root = Path(workdir).resolve()
    try:
        candidate = (root / Path(value).expanduser()).resolve()
    except (OSError, RuntimeError, ValueError):
        return False
    return candidate == root or candidate.is_relative_to(root)


def audit(run_log, workdir):
    """Problems that make a run contaminated; an empty list means clean."""
    problems = []
    init = run_log.init
    if init is None:
        # Without it we cannot tell what was loaded. A run that did nothing (it
        # failed to start, or timed out first) is not contaminated by that alone;
        # execute() still refuses to save a run with no init event.
        if run_log.tool_calls:
            problems.append('no init event: cannot tell which tools were loaded')
    else:
        extra_tools = sorted(set(init.get('tools') or []) - set(ALLOWED_TOOLS))
        if extra_tools:
            problems.append(f'extra tools were loaded: {", ".join(map(str, extra_tools))}')
        servers = init.get('mcp_servers') or []
        if servers:
            names = [s.get('name', '?') if isinstance(s, dict) else str(s) for s in servers]
            problems.append(f'MCP servers were loaded: {", ".join(names)}')
    for call in run_log.tool_calls:
        if call.name not in ALLOWED_TOOLS:
            problems.append(f'used tool {call.name}')
            continue
        paths = list(_paths_in(call.input))
        if not paths:
            problems.append(f'{call.name} call without a path')
        for value in paths:
            if not path_inside(workdir, value):
                problems.append(f'{call.name} outside its folder: {value}')
    return problems


def check_workdir(workdir, repo_root):
    """Refuse a temp folder that sits inside the repository."""
    if Path(workdir).resolve().is_relative_to(Path(repo_root).resolve()):
        raise ConfigError(
            f'the temp folder {workdir} is inside the repository {repo_root}; '
            'set TMPDIR to a folder outside it'
        )


# ---------------------------------------------------------------------------
# Picking and saving the game
# ---------------------------------------------------------------------------

class NoGame(Exception):
    """The run produced no usable game file."""


def pick_game(workdir, final_text):
    """(html_bytes, delivery, extra_files) from the agent's folder or its reply."""
    workdir = Path(workdir)
    game_file = workdir / 'index.html'
    extra = sorted(
        str(p.relative_to(workdir)) for p in workdir.rglob('*')
        if p.is_file() and p != game_file
    )
    if game_file.is_file() and not game_file.is_symlink():
        return game_file.read_bytes(), 'file', extra
    docs = HTML_DOC_RE.findall(final_text or '')
    if len(docs) == 1:
        return docs[0].strip().encode('utf-8') + b'\n', 'reply', extra
    if not docs:
        raise NoGame('no index.html was written and the reply holds no HTML document')
    raise NoGame(f'no index.html was written and the reply holds {len(docs)} HTML documents')


def _toml_value(value):
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return '[' + ', '.join(_toml_value(v) for v in value) + ']'
    return json.dumps(str(value), ensure_ascii=False)


def format_meta(fields):
    """A meta.toml body; None values are left out."""
    lines = [
        '# Written by run_game_models. Fill in outcome, rules_met and note after playing it.'
    ]
    lines += [f'{key} = {_toml_value(value)}' for key, value in fields.items() if value is not None]
    return '\n'.join(lines) + '\n'


def write_result(result_dir, html, meta_text):
    """Write index.html and meta.toml so a failure never leaves a half result."""
    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    tmp_html = result_dir / '.index.html.tmp'
    tmp_meta = result_dir / '.meta.toml.tmp'
    try:
        tmp_html.write_bytes(html)
        tmp_meta.write_text(meta_text, encoding='utf-8')
        os.replace(tmp_html, result_dir / 'index.html')
        os.replace(tmp_meta, result_dir / 'meta.toml')
    finally:
        for tmp in (tmp_html, tmp_meta):
            tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# One run end to end
# ---------------------------------------------------------------------------

SAVED, SKIPPED, FAILED, CONTAMINATED = 'saved', 'skipped', 'failed', 'contaminated'


@dataclass
class Outcome:
    run: RunSpec
    status: str
    message: str = ''
    stats: dict = field(default_factory=dict)
    log_path: Path | None = None
    workdir: Path | None = None
    stop_batch: bool = False
    warnings: list = field(default_factory=list)


def execute(run, *, game_dir, prompt, prompt_version, logs_dir, repo_root, executable,
            runner_version=None, today=None):
    """Run one model and, if clean, save its result. Returns an Outcome."""
    runner = RUNNERS[run.runner]
    argv, extra_env = runner['command'](run, executable)
    env = {**os.environ, **extra_env}

    workdir = Path(tempfile.mkdtemp(prefix='game-run-'))
    try:
        check_workdir(workdir, repo_root)
    except ConfigError:
        shutil.rmtree(workdir, ignore_errors=True)
        raise

    logs_dir = Path(logs_dir) / Path(game_dir).name
    logs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    log_path = logs_dir / f'{run.vendor}-{run.slug}-{stamp}.jsonl'

    outcome = Outcome(run, FAILED, log_path=log_path)
    timed_out = False
    stderr = ''
    with log_path.open('wb') as log_file:
        try:
            proc = subprocess.Popen(
                argv, cwd=workdir, env=env, stdin=subprocess.PIPE,
                stdout=log_file, stderr=subprocess.PIPE, start_new_session=True,
            )
        except OSError as exc:
            shutil.rmtree(workdir, ignore_errors=True)
            outcome.message = f'cannot start {argv[0]}: {exc}'
            outcome.stop_batch = True
            return outcome
        try:
            _, err = proc.communicate(prompt.encode('utf-8'), timeout=run.timeout_minutes * 60)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
            _, err = proc.communicate()
        stderr = (err or b'').decode('utf-8', 'replace').strip()

    with log_path.open(encoding='utf-8', errors='replace') as fh:
        run_log = runner['parse'](fh)
    outcome.stats = run_log.stats()

    # The audit comes first: a contaminated run is reported as such whatever else happened.
    problems = audit(run_log, workdir)
    if problems:
        outcome.status = CONTAMINATED
        outcome.message = '; '.join(problems)
        outcome.workdir = workdir  # kept for inspection
        outcome.stop_batch = True
        return outcome

    try:
        if timed_out:
            outcome.message = f'stopped after the {run.timeout_minutes}-minute limit'
            outcome.stop_batch = True
            return outcome
        if proc.returncode != 0 or run_log.is_error:
            detail = run_log.error_text if run_log.result else (stderr.splitlines() or ['no output'])[-1]
            outcome.message = f'runner error (exit {proc.returncode}): {detail}'
            outcome.stop_batch = True
            return outcome
        if run_log.init is None:
            outcome.status = CONTAMINATED
            outcome.message = 'no init event: cannot tell which tools were loaded'
            outcome.workdir = workdir
            outcome.stop_batch = True
            return outcome
        try:
            html, delivery, extra = pick_game(workdir, run_log.final_text)
        except NoGame as exc:
            outcome.message = str(exc)
            return outcome

        served = outcome.stats.get('served_model')
        if served and not served.startswith(run.model):
            outcome.warnings.append(f'asked for {run.model} but {served} answered')
        fields = {
            'name': run.name,
            'date': today or datetime.date.today(),
            'prompt_version': prompt_version,
            'runner': run.runner,
            'runner_version': runner_version,
            'model': run.model,
            'served_model': served,
            'api_seconds': outcome.stats.get('api_seconds'),
            'output_tokens': outcome.stats.get('output_tokens'),
            'turns': outcome.stats.get('turns'),
            'cost_usd': outcome.stats.get('cost_usd'),
            'max_output_tokens': run.max_output_tokens,
            'timeout_minutes': run.timeout_minutes,
            'delivery': delivery,
            'extra_files': extra or None,
        }
        write_result(run.result_dir(game_dir), html, format_meta(fields))
        outcome.status = SAVED
        if delivery == 'reply':
            outcome.warnings.append('no index.html was written; saved the HTML from the reply')
        return outcome
    finally:
        if outcome.status != CONTAMINATED:
            shutil.rmtree(workdir, ignore_errors=True)
