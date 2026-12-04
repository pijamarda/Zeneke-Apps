"""The AI judge of evaluate_game_results: one isolated, audited, read-only claude run
per result, which decides every numbered rule of the prompt with evidence.

The judge sees only a temp folder holding the prompt, the game, the browser
screenshots and the automatic check results. Nothing in it names the model that
wrote the game. It may only Read files there, and its run is audited like a game
run: a run that touched anything else is rejected.
"""
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import runner

JUDGE_MODEL = 'claude-opus-5-5'
JUDGE_TIMEOUT_MINUTES = 15
JUDGE_MAX_OUTPUT_TOKENS = 64000
JUDGE_TOOLS = ('Read',)

JUDGE_SYSTEM_PROMPT = (
    'You are a strict, fair judge of browser games written by AI models. '
    'Only read the files in the current folder. Your final reply must be a single JSON object and nothing else.'
)

JUDGE_PROMPT = '''Judge a browser game against the numbered rules of the prompt it was written for.

The current folder holds:
- prompt.md: the prompt the game was written for. Its numbered rules 1 to {rules_total} are what you judge.
- index.html: the game, exactly as the model delivered it.
- screenshots/: pictures taken in a headless browser, under the same sandbox as the gallery
  (no network, no storage): {screenshot_list}.
  01-start after loading, 02-started after pressing Space and Enter (plus a click only if the keys
  changed nothing), 03-moved after holding each arrow key, 04-paused after pressing P.
- checks.json: results of automatic checks (static code checks, the browser smoke test and, when
  the game exposes window.gameState, play-tests). Treat them as facts. "rule" is the rule a check covers.

Read every file first. Then decide each rule from 1 to {rules_total}:
- pass only when the game clearly does what the rule asks; a missing or half-done feature fails;
- when the code and the screenshots disagree, trust what the game visibly does;
- the evidence must cite code by line number, or a screenshot by name, in one or two sentences.

Reply with only this JSON object, one entry per rule, in order, nothing before or after it:
{{"rules": [{{"rule": 1, "pass": true, "evidence": "..."}}, ...]}}
'''


@dataclass
class JudgeOutcome:
    verdicts: dict | None = None   # {rule number: (passed, evidence)} when it worked
    error: str = ''
    stats: dict = field(default_factory=dict)
    log_path: Path | None = None
    workdir: Path | None = None    # kept for inspection when contaminated


class BadVerdict(Exception):
    """The judge's reply is not one valid verdict per rule."""


def parse_verdicts(text, rules_total):
    """{rule: (passed, evidence)} from the judge's reply, or raise BadVerdict."""
    decoder = json.JSONDecoder()
    found = None
    for start in (i for i, ch in enumerate(text or '') if ch == '{'):
        try:
            value, _ = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and 'rules' in value:
            found = value  # keep the last one
    if found is None:
        raise BadVerdict('the reply holds no JSON object with "rules"')
    rules = found['rules']
    if not isinstance(rules, list):
        raise BadVerdict('"rules" is not a list')
    verdicts = {}
    for entry in rules:
        if not isinstance(entry, dict):
            raise BadVerdict('a rule entry is not an object')
        number, passed, evidence = entry.get('rule'), entry.get('pass'), entry.get('evidence', '')
        if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= rules_total:
            raise BadVerdict(f'rule number {number!r} is out of range 1-{rules_total}')
        if not isinstance(passed, bool):
            raise BadVerdict(f'rule {number}: "pass" is not true or false')
        if number in verdicts:
            raise BadVerdict(f'rule {number} appears twice')
        verdicts[number] = (passed, str(evidence).strip())
    missing = sorted(set(range(1, rules_total + 1)) - set(verdicts))
    if missing:
        raise BadVerdict(f'rules missing from the reply: {", ".join(map(str, missing))}')
    return verdicts


def run_judge(*, prompt, html, screenshots, checks, rule_map, rules_total, log_path, repo_root,
              executable, model=JUDGE_MODEL, timeout_minutes=JUDGE_TIMEOUT_MINUTES):
    """Run the judge on one result. Never raises for a judge failure: see JudgeOutcome.error."""
    spec = runner.RunSpec(model=model, slug='judge', vendor='judge',
                          max_output_tokens=JUDGE_MAX_OUTPUT_TOKENS, timeout_minutes=timeout_minutes)
    argv, extra_env = runner.claude_command(spec, executable, allowed_tools=JUDGE_TOOLS,
                                            system_prompt=JUDGE_SYSTEM_PROMPT)
    names = [Path(p).name for p in screenshots]
    check_rows = [{**c.as_dict(), 'rule': rule_map.get(c.id)} for c in checks]

    def setup(workdir):
        (workdir / 'prompt.md').write_text(prompt, encoding='utf-8')
        (workdir / 'index.html').write_bytes(html if isinstance(html, bytes) else html.encode('utf-8'))
        (workdir / 'checks.json').write_text(json.dumps(check_rows, indent=2), encoding='utf-8')
        if screenshots:
            (workdir / 'screenshots').mkdir()
            for path in screenshots:
                shutil.copyfile(path, workdir / 'screenshots' / Path(path).name)

    instructions = JUDGE_PROMPT.format(
        rules_total=rules_total,
        screenshot_list=', '.join(names) if names else 'none were taken (the browser checks did not run)',
    )
    agent = runner.run_agent(argv, extra_env, prompt=instructions, timeout_seconds=timeout_minutes * 60,
                             log_path=log_path, repo_root=repo_root, parse=runner.parse_claude_log, setup=setup)
    outcome = JudgeOutcome(log_path=agent.log_path, stats=agent.log.stats())
    keep = False
    try:
        if agent.start_error:
            outcome.error = agent.start_error
            return outcome
        problems = runner.audit(agent.log, agent.workdir, allowed_tools=JUDGE_TOOLS)
        if problems:
            keep = True
            outcome.workdir = agent.workdir
            outcome.error = 'judge run contaminated: ' + '; '.join(problems)
            return outcome
        if agent.timed_out:
            outcome.error = f'judge stopped after the {timeout_minutes}-minute limit'
            return outcome
        if agent.returncode != 0 or agent.log.is_error:
            outcome.error = f'judge runner error (exit {agent.returncode}): {agent.error_detail}'
            return outcome
        if agent.log.init is None:
            keep = True
            outcome.workdir = agent.workdir
            outcome.error = 'judge run contaminated: no init event, cannot tell which tools were loaded'
            return outcome
        try:
            outcome.verdicts = parse_verdicts(agent.log.final_text, rules_total)
        except BadVerdict as exc:
            outcome.error = f'judge reply unusable: {exc}'
        return outcome
    finally:
        if not keep:
            shutil.rmtree(agent.workdir, ignore_errors=True)
