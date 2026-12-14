"""Generate gallery results by running a game's prompt against a list of models.

Used by the run_game_models management command, on the owner's machine only.
Each run happens in an empty temp folder outside the repository, with an agent
that may only read, write and edit files there. After the run, its log is
audited; a run that touched anything outside its folder is never saved.

Two runners are supported: claude (Claude Code) and agy (Antigravity CLI,
for Gemini models). See RUNNERS at the end of the runner sections.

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

# Failures that are the model's own doing. Anything else is treated as an
# infrastructure problem and stops the batch (see classify_failure).
OUTPUT_LIMIT, TIMEOUT, NO_HTML = 'output_limit', 'timeout', 'no_html'
FAILURE_LABELS = {
    OUTPUT_LIMIT: 'used up its output-token limit',
    TIMEOUT: 'hit the time limit',
    NO_HTML: 'delivered no HTML',
}
OUTPUT_LIMIT_RE = re.compile(r'exceeded the \d+ output token maximum', re.IGNORECASE)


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

    def has_game(self, game_dir):
        return (self.result_dir(game_dir) / 'index.html').is_file()

    def failure_record(self, game_dir):
        """The recorded failure reason when the folder holds a failed run, else None."""
        return read_failure(self.result_dir(game_dir))

    def has_result(self, game_dir):
        return self.has_game(game_dir) or self.failure_record(game_dir) is not None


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
    denied: list = field(default_factory=list)   # actions the runner refused (agy)
    notes_dirs: tuple = ()                       # runner folders this run may use (agy)
    notes_root: Path | None = None               # where those folders live (the run's ~/.gemini)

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


def claude_command(run, executable, *, allowed_tools=ALLOWED_TOOLS, system_prompt=SAVE_INSTRUCTION):
    """Argument list and extra environment for one claude run (no shell).

    The evaluation judge reuses it with allowed_tools=('Read',) and its own
    system prompt; game runs use the defaults.
    """
    argv = [
        executable, '-p',
        '--model', run.model,
        '--restricted',
        '--tools', ','.join(allowed_tools),
        '--allowedTools', *(f'{tool}(./**)' for tool in allowed_tools),
        '--permission-mode', 'dontAsk',
        '--strict-mcp-config',
        '--disable-slash-commands',
        '--no-session-persistence',
        '--append-system-prompt', system_prompt,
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


def cli_version(executable):
    try:
        done = subprocess.run([executable, '--version'], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() or None


claude_version = cli_version  # used by evaluate_game_results


def claude_invocation(run, executable, prompt):
    argv, env = claude_command(run, executable)
    return argv, env, prompt


# ---------------------------------------------------------------------------
# agy (Antigravity CLI) runner
# ---------------------------------------------------------------------------
# agy cannot drop tools or skip the owner's settings, so isolation relies on
# its permission mode (only edits inside the workspace are approved; anything
# else is refused without asking in print mode) and on a stricter audit.

# write_file and read_file are the names agy actually used on 2026-12-14; the
# others are the names its docs list, kept in case a version uses them.
# list_dir is allowed too (inside the folder only): agy agents like to look first.
AGY_FILE_TOOLS = (
    'write_file', 'read_file', 'edit_file',
    'view_file', 'write_to_file', 'replace_file_content', 'multi_replace_file_content', 'list_dir',
)
# In print mode a refused command ends the agent's turn, so say up front that
# there is nothing to look at and no shell (claude simply has no such tool).
AGY_INSTRUCTION = ('The current folder is empty. Shell commands are not available: any command is '
                   'refused and ends your turn. Use your file tools to write index.html.')
AGY_PATH_KEY_RE = re.compile(r'path|file|dir', re.IGNORECASE)
# Only an id this specific may widen the audit to a folder under ~/.gemini.
CONVERSATION_ID_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{15,}')


def agy_command(run, executable, prompt):
    """Argument list, extra environment and stdin for one agy run (no shell)."""
    argv = [
        executable,
        '-p', f'{prompt.rstrip()}\n\n{SAVE_INSTRUCTION} {AGY_INSTRUCTION}\n',
        '--model', run.model,
        '--mode', 'accept-edits',
        '--sandbox',
        '--disable-slash-commands',
        '--output-format', 'stream-json',
    ]
    return argv, {}, ''


@dataclass
class AgyRunLog(RunLog):
    conversation_id: str | None = None
    response_seconds: float = 0.0
    response_steps: int = 0

    @property
    def is_error(self):
        return self.result is None or self.result.get('status') != 'SUCCESS'

    @property
    def error_text(self):
        if self.result is None:
            return 'the runner ended without a result'
        return str(self.result.get('error') or self.result.get('status') or 'error')

    def stats(self):
        r = self.result or {}
        usage = r.get('usage') or {}
        if self.response_steps:
            seconds = self.response_seconds
        else:
            seconds = r.get('duration_seconds')
        return {
            'api_seconds': round(seconds) if isinstance(seconds, (int, float)) else None,
            'output_tokens': usage.get('output_tokens'),
            'thinking_tokens': usage.get('thinking_tokens'),
            'turns': r.get('num_turns'),
            'cost_usd': None,
            'served_model': None,  # agy only echoes the requested model
        }

    def served_model(self):
        return None


def parse_agy_log(lines):
    """Read agy stream-json lines into an AgyRunLog. Unparseable lines are skipped."""
    log = AgyRunLog()
    tools_by_step = {}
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
        kind = event.get('event')
        payload = event.get(kind) if isinstance(event.get(kind), dict) else event
        if not log.conversation_id:
            cid = event.get('conversation_id') or payload.get('conversation_id')
            log.conversation_id = cid if isinstance(cid, str) and CONVERSATION_ID_RE.fullmatch(cid) else None
        if kind == 'init' and log.init is None:
            log.init = payload
        elif kind == 'step_update':
            step_type = payload.get('step_type')
            if step_type == 'tool':
                info = payload.get('tool_info') if isinstance(payload.get('tool_info'), dict) else {}
                params = info.get('parameters')
                call = ToolCall(str(info.get('name') or payload.get('tool_name')),
                                params if isinstance(params, dict) else {})
                key = payload.get('step_index')
                if key is None:
                    log.tool_calls.append(call)
                elif key in tools_by_step:
                    # A later update of the same step: keep the fullest view of it.
                    if call.input or not tools_by_step[key].input:
                        tools_by_step[key].name, tools_by_step[key].input = call.name, call.input
                else:
                    tools_by_step[key] = call
                    log.tool_calls.append(call)
            elif step_type == 'agent_response' and payload.get('state') == 'DONE':
                seconds = payload.get('duration_seconds')
                if isinstance(seconds, (int, float)):
                    log.response_seconds += seconds
                    log.response_steps += 1
        elif kind == 'result':
            log.result = payload
            log.final_text = payload.get('response') if isinstance(payload.get('response'), str) else ''
            denied = payload.get('denied_actions') or []
            log.denied = [d for d in denied] if isinstance(denied, list) else [denied]
    if log.conversation_id:
        log.notes_dirs = (log.conversation_id,)
    return log


def agy_paths(tool_input):
    """Every string parameter whose name mentions a path, file or folder."""
    for key, value in tool_input.items():
        if not AGY_PATH_KEY_RE.search(str(key)):
            continue
        if isinstance(value, str):
            yield value
        elif isinstance(value, list):
            yield from (v for v in value if isinstance(v, str))


# agy keeps state that carries over between conversations under
# ~/.gemini/antigravity-cli (conversation summaries, brain notes, implicit
# memory, history), and loads global rules, skills and MCP servers from other
# places in the home folder. Each run therefore gets a throwaway HOME holding a
# copy of antigravity-cli without that memory: sign-in, settings, account
# state and its bundled files only.
AGY_STATE_DIR = '.gemini/antigravity-cli'
AGY_MEMORY = {
    'brain', 'conversations', 'implicit', 'conversation_summaries.db', 'jetbox_summaries_proto.pb',
    'history.jsonl', 'log', 'cli.log', 'crashes', 'presence',
}
AGY_TOKEN = f'{AGY_STATE_DIR}/antigravity-oauth-token-unified'


def make_run_home(state_dir, real_home=None, skip=frozenset()):
    """A new temp folder holding a copy of <real_home>/<state_dir>, minus the names in skip."""
    real_home = Path(real_home or Path.home())
    home = Path(tempfile.mkdtemp(prefix='game-home-'))
    source = real_home / state_dir
    if source.is_dir():
        shutil.copytree(source, home / state_dir, symlinks=True,
                        ignore=lambda folder, names: [n for n in names if n in skip])
    return home


def agy_preflight(home=None):
    """Warnings before the first agy run: only a missing sign-in, now that runs get their own home."""
    token = Path(home or Path.home()) / AGY_TOKEN
    if not token.is_file():
        return [f'{token} not found: sign in by running agy once, or the runs will fail']
    return []


RUNNERS = {
    'claude': {
        'invocation': claude_invocation,
        'parse': parse_claude_log,
        'version': cli_version,
        'default_executable': 'claude',
        'allowed_tools': ALLOWED_TOOLS,
        'paths': None,
        'check_init_tools': True,
        'output_cap': True,
        'preflight': None,
        'home': None,
    },
    'agy': {
        'invocation': agy_command,
        'parse': parse_agy_log,
        'version': cli_version,
        'default_executable': 'agy',
        'allowed_tools': AGY_FILE_TOOLS,
        'paths': agy_paths,
        'check_init_tools': False,
        'output_cap': False,
        'preflight': agy_preflight,
        'home': (AGY_STATE_DIR, AGY_MEMORY, AGY_TOKEN),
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


def path_inside(workdir, value, notes_dirs=(), notes_root=None):
    """True when value, resolved against workdir (with .. and symlinks), stays inside it.

    notes_dirs: folder names (agy's conversation id) that mark the runner's own
    per-run folder under ~/.gemini; a path inside one of those also counts.
    """
    root = Path(workdir).resolve()
    try:
        candidate = (root / Path(value).expanduser()).resolve()
    except (OSError, RuntimeError, ValueError):
        return False
    if candidate == root or candidate.is_relative_to(root):
        return True
    if notes_dirs:
        try:
            gemini = Path(notes_root or Path.home() / '.gemini').resolve()
        except (OSError, RuntimeError):
            return False
        if candidate.is_relative_to(gemini):
            parts = candidate.relative_to(gemini).parts
            return any(name in parts for name in notes_dirs)
    return False


def audit(run_log, workdir, allowed_tools=ALLOWED_TOOLS, *, paths=None, check_init_tools=True):
    """Problems that make a run contaminated; an empty list means clean."""
    paths = paths or _paths_in
    problems = []
    init = run_log.init
    if init is None:
        # Without it we cannot tell what was loaded. A run that did nothing (it
        # failed to start, or timed out first) is not contaminated by that alone;
        # execute() still refuses to save a run with no init event.
        if run_log.tool_calls:
            problems.append('no init event: cannot tell which tools were loaded')
    else:
        extra_tools = sorted(set(init.get('tools') or []) - set(allowed_tools)) if check_init_tools else []
        if extra_tools:
            problems.append(f'extra tools were loaded: {", ".join(map(str, extra_tools))}')
        servers = init.get('mcp_servers') or []
        if servers:
            names = [s.get('name', '?') if isinstance(s, dict) else str(s) for s in servers]
            problems.append(f'MCP servers were loaded: {", ".join(names)}')
    for call in run_log.tool_calls:
        if call.name not in allowed_tools:
            problems.append(f'used tool {call.name}')
            continue
        call_paths = list(paths(call.input))
        if not call_paths:
            problems.append(f'{call.name} call without a path')
        for value in call_paths:
            if not path_inside(workdir, value, run_log.notes_dirs, run_log.notes_root):
                problems.append(f'{call.name} outside its folder: {value}')
    for action in run_log.denied:
        if isinstance(action, dict):
            action = action.get('display_name') or action.get('action') or json.dumps(action)
        problems.append(f'the runner refused an action: {action}')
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


def classify_failure(*, timed_out=False, no_game=False, error_text=''):
    """OUTPUT_LIMIT, TIMEOUT or NO_HTML for a failure caused by the model, else None."""
    if timed_out:
        return TIMEOUT
    if no_game:
        return NO_HTML
    if error_text and OUTPUT_LIMIT_RE.search(error_text):
        return OUTPUT_LIMIT
    return None


def read_failure(result_dir):
    """The `failure` field of <result_dir>/meta.toml, or None."""
    path = Path(result_dir) / 'meta.toml'
    if not path.is_file():
        return None
    try:
        with path.open('rb') as fh:
            value = tomllib.load(fh).get('failure')
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None
    return value if isinstance(value, str) and value else None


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


META_HEADER = '# Written by run_game_models. Fill in outcome, rules_met and note after playing it.'
FAILURE_HEADER = '# Written by run_game_models: this run failed, so there is no game to play.'


def format_meta(fields, header=META_HEADER):
    """A meta.toml body; None values are left out."""
    lines = [header]
    lines += [f'{key} = {_toml_value(value)}' for key, value in fields.items() if value is not None]
    return '\n'.join(lines) + '\n'


def write_failure(result_dir, meta_text):
    """Write a failure record (meta.toml only), replacing any earlier one atomically."""
    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    tmp_meta = result_dir / '.meta.toml.tmp'
    try:
        tmp_meta.write_text(meta_text, encoding='utf-8')
        os.replace(tmp_meta, result_dir / 'meta.toml')
    finally:
        tmp_meta.unlink(missing_ok=True)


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
# Running an agent in an isolated folder (game runs and the evaluation judge)
# ---------------------------------------------------------------------------

@dataclass
class AgentRun:
    """How an agent process ended, with its parsed log."""
    log: RunLog
    log_path: Path
    workdir: Path
    returncode: int | None = None
    timed_out: bool = False
    stderr: str = ''
    start_error: str = ''

    @property
    def error_detail(self):
        if self.log.result:
            return self.log.error_text
        return (self.stderr.splitlines() or ['no output'])[-1]


def run_agent(argv, extra_env, *, prompt, timeout_seconds, log_path, repo_root, parse, setup=None):
    """Start argv in a new, empty temp folder outside the repository and capture its log.

    setup(workdir) may copy input files into the folder first. The caller
    decides whether to delete the folder or keep it for inspection.
    """
    workdir = Path(tempfile.mkdtemp(prefix='game-run-'))
    try:
        check_workdir(workdir, repo_root)
        if setup is not None:
            setup(workdir)
    except BaseException:
        shutil.rmtree(workdir, ignore_errors=True)
        raise

    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    agent = AgentRun(RunLog(), log_path, workdir)
    with log_path.open('wb') as log_file:
        try:
            proc = subprocess.Popen(
                argv, cwd=workdir, env={**os.environ, **extra_env}, stdin=subprocess.PIPE,
                stdout=log_file, stderr=subprocess.PIPE, start_new_session=True,
            )
        except OSError as exc:
            agent.start_error = f'cannot start {argv[0]}: {exc}'
            return agent
        try:
            _, err = proc.communicate(prompt.encode('utf-8'), timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            agent.timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
            _, err = proc.communicate()
        agent.stderr = (err or b'').decode('utf-8', 'replace').strip()
        agent.returncode = proc.returncode

    with log_path.open(encoding='utf-8', errors='replace') as fh:
        agent.log = parse(fh)
    return agent


def log_file_path(logs_dir, game_dir, name):
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    return Path(logs_dir) / Path(game_dir).name / f'{name}-{stamp}.jsonl'


# ---------------------------------------------------------------------------
# One run end to end
# ---------------------------------------------------------------------------

SAVED, BROKEN, SKIPPED, FAILED, CONTAMINATED = 'saved', 'broken', 'skipped', 'failed', 'contaminated'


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
    failure: str | None = None    # OUTPUT_LIMIT, TIMEOUT or NO_HTML when BROKEN
    recorded: bool = False        # a failure record was written to the library


def run_fields(run, stats, *, prompt_version, runner_version, today=None):
    """meta.toml fields every run records, whether it produced a game or not."""
    return {
        'name': run.name,
        'date': today or datetime.date.today(),
        'prompt_version': prompt_version,
        'runner': run.runner,
        'runner_version': runner_version,
        'model': run.model,
        'served_model': stats.get('served_model'),
        'api_seconds': stats.get('api_seconds'),
        'output_tokens': stats.get('output_tokens'),
        'turns': stats.get('turns'),
        'thinking_tokens': stats.get('thinking_tokens'),
        'cost_usd': stats.get('cost_usd'),
        'max_output_tokens': run.max_output_tokens if RUNNERS[run.runner]['output_cap'] else None,
        'timeout_minutes': run.timeout_minutes,
    }


def execute(run, **kwargs):
    """Run one model; save its game, or record its failure if the model caused it."""
    spec = RUNNERS[run.runner].get('home')
    if not spec:
        return _execute(run, **kwargs)
    state_dir, skip, token = spec
    home = make_run_home(state_dir, skip=skip)
    try:
        return _execute(run, home=home, **kwargs)
    finally:
        keep_refreshed_sign_in(home, token)
        shutil.rmtree(home, ignore_errors=True)


def keep_refreshed_sign_in(home, token_name, real_home=None):
    """If the run refreshed the sign-in token, copy it back so the real one stays current."""
    used, real = Path(home) / token_name, Path(real_home or Path.home()) / token_name
    try:
        if used.is_file() and real.is_file() and used.read_bytes() != real.read_bytes():
            shutil.copy2(used, real)
    except OSError:
        pass


def _execute(run, *, game_dir, prompt, prompt_version, logs_dir, repo_root, executable,
             runner_version=None, today=None, home=None):
    runner = RUNNERS[run.runner]
    argv, extra_env, stdin_text = runner['invocation'](run, executable, prompt)
    if home is not None:
        extra_env = {**extra_env, 'HOME': str(home)}
    log_path = log_file_path(logs_dir, game_dir, f'{run.vendor}-{run.slug}')
    outcome = Outcome(run, FAILED, log_path=log_path)

    agent = run_agent(
        argv, extra_env, prompt=stdin_text, timeout_seconds=run.timeout_minutes * 60,
        log_path=log_path, repo_root=repo_root, parse=runner['parse'],
    )
    if agent.start_error:
        shutil.rmtree(agent.workdir, ignore_errors=True)
        outcome.message = agent.start_error
        outcome.stop_batch = True
        return outcome

    run_log = agent.log
    if home is not None:
        run_log.notes_root = Path(home) / '.gemini'
    outcome.stats = run_log.stats()
    fields = run_fields(run, outcome.stats, prompt_version=prompt_version,
                        runner_version=runner_version, today=today)
    served = outcome.stats.get('served_model')
    if served and not served.startswith(run.model):
        outcome.warnings.append(f'asked for {run.model} but {served} answered')

    def record_failure(reason, detail):
        outcome.status = BROKEN
        outcome.failure = reason
        outcome.message = f'{FAILURE_LABELS[reason]} ({detail})'
        if run.has_game(game_dir):
            # --force over a real game: a failed rerun never replaces it.
            outcome.message += '; the existing game was kept'
            return outcome
        record = {
            **{k: fields[k] for k in ('name', 'date', 'prompt_version')},
            'outcome': 'broken',
            'failure': reason,
            'failure_detail': detail,
            **{k: v for k, v in fields.items() if k not in ('name', 'date', 'prompt_version')},
        }
        write_failure(run.result_dir(game_dir), format_meta(record, FAILURE_HEADER))
        outcome.recorded = True
        return outcome

    # The audit comes first: a contaminated run is reported as such whatever else happened.
    problems = audit(run_log, agent.workdir, runner['allowed_tools'],
                     paths=runner['paths'], check_init_tools=runner['check_init_tools'])
    if problems:
        outcome.status = CONTAMINATED
        outcome.message = '; '.join(problems)
        outcome.workdir = agent.workdir  # kept for inspection
        outcome.stop_batch = True
        return outcome

    try:
        if agent.timed_out:
            return record_failure(TIMEOUT, f'stopped after the {run.timeout_minutes}-minute limit')
        if agent.returncode != 0 or run_log.is_error:
            detail = f'runner error (exit {agent.returncode}): {agent.error_detail}'
            reason = classify_failure(error_text=agent.error_detail)
            if reason is None:
                outcome.message = detail
                outcome.stop_batch = True
                return outcome
            return record_failure(reason, detail)
        if run_log.init is None:
            outcome.status = CONTAMINATED
            outcome.message = 'no init event: cannot tell which tools were loaded'
            outcome.workdir = agent.workdir
            outcome.stop_batch = True
            return outcome
        try:
            html, delivery, extra = pick_game(agent.workdir, run_log.final_text)
        except NoGame as exc:
            return record_failure(NO_HTML, str(exc))

        fields.update({'delivery': delivery, 'extra_files': extra or None})
        write_result(run.result_dir(game_dir), html, format_meta(fields))
        outcome.status = SAVED
        if delivery == 'reply':
            outcome.warnings.append('no index.html was written; saved the HTML from the reply')
        return outcome
    finally:
        if outcome.status != CONTAMINATED:
            shutil.rmtree(agent.workdir, ignore_errors=True)

