# Design

## Context

- `games/runner.py` runs one model per `[[run]]`. Today every failure sets `stop_batch = True`, except "no HTML" (`NoGame`), which fails without stopping. Nothing is written for a failed run.
- `has_result()` is simply "`index.html` exists".
- `library._load_result` drops any model folder without `index.html`, so a failure record would be invisible today.
- The gallery serves games with `views.GAME_CSP` (a sandbox with scripts allowed, no network, opaque origin).
- Playwright isn't installed. Node and a system Chromium are present, but the evaluator should not depend on them.
- The Haiku 5.5 log that prompted this change: 4 assistant turns of thinking only, an auto-continue message between them, then a `result` event with `is_error: true`, exit code 1 and the text `API Error: Claude's response exceeded the 64000 output token maximum…`.

## Goals / Non-Goals

**Goals:**
- Never lose a model's failure. Never stop a batch for one.
- Score any result, old or new, with no human in the loop. A human can still override any value.
- Keep evaluation as reproducible as the runs: same judge, same inputs, recorded cost.

**Non-Goals:**
- Judging fun, difficulty or looks beyond what the rules state.
- Running the evaluator in production or CI. It's an owner-machine command, like `run_game_models`.

## Decisions

### 1. Model failures are an allowlist; everything else is infrastructure

A failure counts as the model's own only when it matches one of these:

| reason | signal |
|---|---|
| `output_limit` | runner error text matches `exceeded the \d+ output token maximum` |
| `timeout` | the run hit `timeout_minutes` |
| `no_html` | an accepted run left no `index.html` and its reply had no single HTML document (`NoGame`) |

Any other error stops the batch, as today. That includes usage limits, authentication, unknown models, a runner that cannot start, and any unrecognised error text. Misclassifying an infrastructure problem as "broken" would put a false result into the gallery. Misclassifying a model failure as infrastructure only stops the batch, which the owner then sees. So the default leans toward stopping. Contamination keeps its own path: it stops the batch and records nothing.

The alternative was classifying infrastructure errors by pattern and treating the rest as the model's fault. That was rejected: a new kind of CLI error would silently turn into a "broken" result.

A timeout counts as the model's failure. With 45 minutes and no network dependency beyond the API, a run that is still going at the limit is the model not converging.

### 2. A failure record is a `meta.toml` without `index.html`

The record has the same measurement fields as a saved run, plus `outcome = "broken"`, `failure = "<reason>"` and `failure_detail = "<runner message>"`. The `failure` field is how the runner and the gallery recognise it.

- `RunSpec.has_result` becomes: `index.html` exists, **or** `meta.toml` parses and has a `failure`.
- With `--force`: a new success replaces anything. A new model failure replaces only an old failure record, never a real game. An infrastructure failure replaces nothing.
- The record is written atomically, like `write_result`.

### 3. Pac-Man runs at 128000 tokens

`pacman/runs.toml` `[defaults]` gets `max_output_tokens = 128000`. This is a per-game value that `meta.toml` already records, so no code is involved. Arkanoid stays at 64000.

### 4. Evaluation pipeline

`games/evaluation.py` holds the logic. `evaluate_game_results` is a thin command over it. For each result:

1. **Failure record?** Write an evaluation with 0 rules met, outcome `broken` and the failure as evidence. Stop here.
2. **Static checks** (`static.*`): regex scans of the HTML, each returning pass/fail plus the matching line.
   - `no_storage`: localStorage, sessionStorage, document.cookie, indexedDB.
   - `no_external`: `src=`/`href=` with `http(s)://` or `//`, `@import url(http`, fetch/XMLHttpRequest/WebSocket/EventSource.
   - `web_audio`: AudioContext or webkitAudioContext.
   - `canvas`: a `<canvas` element or `createElement('canvas')`.
3. **Browser smoke test** (`smoke.*`), in Playwright Chromium, headless, with a 900x1000 viewport.
   - The game is served from a fake origin through `page.route`, with `views.GAME_CSP` as its header. This is the same policy the gallery uses, without running Django.
   - Steps: load and wait 2 s, then take `01-start.png`. Click the centre and press Space and Enter, wait 1 s, then take `02-started.png`. Hold each arrow key for 0.5 s, then take `03-moved.png`. Press P, wait 0.5 s, then take `04-paused.png`.
   - Checks: `loads` (no `pageerror` and no CSP-blocked request in the first 5 s), `draws` (the canvas has more than one colour, read through `getImageData` in the page), `reacts` (`02` or `03` differs from `01`).
4. **Play-tests** (`play.*`) run only if `typeof window.gameState === 'object'` after load.
   - They're a generic set that reads the Pac-Man rule-25 shape. Each one is skipped, not failed, when a field it needs is missing.
   - `hook_shape`: every field and allowed value of rule 25.
   - `start_to_playing`: `screen` goes from `start` to `playing` after the start input.
   - `pause`: P gives `paused`, and P again gives back `playing`.
   - `moves`: the hero's tile changes while a direction is held.
   - `eats_dots`: `dotsLeft` goes down within 10 s of movement.
   - `enemies_leave_pen`: at least one enemy's `mode` isn't `pen` within 20 s.
   - Total play-test time is capped at 60 s.
5. **Judge.** Copy `prompt.md`, `index.html`, the screenshots and `checks.json` (all check results) into a new temp folder outside the repo. Run `claude -p` there with the judge model, the tool list reduced to `Read`, and the same restrictions and audit as a game run (see decision 6). The judge isn't told which model wrote the game.
   - Its instructions say to reply with only a JSON object: `{"rules": [{"rule": n, "pass": true|false, "evidence": "..."}]}` with one entry per rule `1..rules_total`, where evidence cites a line or a screenshot.
   - The evaluator takes the last JSON object from the reply and rejects it unless every rule appears exactly once.
6. **Merge.** Each check declares whether it's *conclusive on fail only* (canvas, web_audio, every smoke and play-test except hook_shape) or *conclusive both ways* (no_storage, no_external, hook_shape). Each game's `checks.toml` maps check ids to rule numbers. For a mapped rule, a conclusive check result is the verdict (`source = "static"|"smoke"|"play"`). Otherwise the judge decides (`source = "judge"`). With `--no-judge`, rules that no check settles are recorded as `pass = "unknown"` and don't count toward rules met.
7. **Automatic outcome:** `broken` if `smoke.loads` or `smoke.draws` failed, `first-try` otherwise. Results in the library are the model's unedited output, and a human fix is recorded by hand in `meta.toml`, which wins.

### 5. Per-game rule mapping in `<game>/checks.toml`

```toml
# arkanoid/checks.toml          # pacman/checks.toml
[rules]                         [rules]
"static.no_external" = 1        "static.no_external" = 1
"static.no_storage" = 2         "static.no_storage" = 2
"static.canvas" = 4             "static.canvas" = 4
"static.web_audio" = 18         "static.web_audio" = 22
                                "play.hook_shape" = 25
                                "play.pause" = 7
                                "play.moves" = 5
                                "play.eats_dots" = 11
                                "play.enemies_leave_pen" = 12
                                "play.start_to_playing" = 21
```

Checks stay generic in code, and the rule numbers live with the prompt they belong to. Without `checks.toml`, the judge decides every rule. A game whose prompt changes updates its mapping in the same commit, as already done for `prompt_version`.

### 6. Reusing the runner's isolation for the judge

`claude_command` and `audit` gain an `allowed_tools` parameter (default: Read, Write, Edit, as today), and the judge passes `('Read',)`. Temp-folder creation, the repository check, log capture to `run-logs/<game>/judge-<vendor>-<slug>-<stamp>.jsonl`, the timeout and cost stats all come from the same code paths, factored out of `execute` into a helper both callers use. The judge's defaults are model `claude-opus-5-5`, 64000 output tokens and a 15-minute timeout. Model and timeout can be changed with `--judge-model` and `--judge-timeout`, and both are recorded.

Opus 5.5 is the default judge because it's the strongest plan model, so a run costs nothing extra on top of the plan. It also belongs to the same family as most contestants. That bias is accepted: it's equal across the Claude models being compared, the evidence lines make it checkable, and manual values still win.

### 7. `evaluation.toml` per result

```toml
evaluator_version = 1
date = 2026-12-05
prompt_version = 1
judge_model = "claude-opus-5-5"   # absent with --no-judge
judge_runner_version = "..."
judge_cost_usd = 0.41
rules_total = 25
rules_met = 19
outcome = "first-try"

[[rule]]
number = 13
pass = false
source = "judge"
evidence = "Enemies 3 and 4 both use the hero's tile as target (line 412, 431)."
```

It's written atomically next to `meta.toml`, which is never opened for writing. A result counts as evaluated when `evaluation.toml` parses and its `prompt_version` equals the game's.

### 8. Gallery reading

- `Result` gains these fields:
  - `failure`: from `meta.toml`.
  - `auto_outcome`, `auto_rules_met` and `failed_rules`: from `evaluation.toml`, as a list of number and evidence.
  - `outcome_is_auto` and `rules_met_is_auto`.
- `_load_result` accepts a folder without `index.html` when `meta.toml` has `failure`.
- The play view returns 404 when there's no game file.
- The result page shows the failure text instead of the frame, and lists failed rules.
- "Automatic" is shown as a small "(auto)" label next to the value.

### 9. Playwright as an optional dependency group

`uv add --group eval playwright` puts it in a dependency group that `uv sync` doesn't install by default. Production keeps its current dependencies. The owner runs `uv run --group eval playwright install chromium` once.
- **If Playwright is missing,** the command still runs the static checks and the judge (without screenshots), records the smoke checks as skipped, and prints how to install it.
- **Tests that need a browser** are skipped when Playwright or its Chromium is missing.

## Risks / Trade-offs

- [The judge is wrong on some rules] → Every verdict carries evidence. Deterministic checks win where they apply. Manual values win in the gallery. Calibrate once by evaluating every Arkanoid result and having the owner check a sample against play: the two with a hand-written `rules_met` (Opus 5, Sonnet 4.6) and two others (task 6.2).
- [Smoke-test inputs don't start every game: some may need a specific key] → `reacts` is conclusive only on failure, and it's mapped to no rule, so a missed start can't fail a rule by itself. The judge sees the screenshots and decides.
- [Screenshots differ only because of an idle animation, so `reacts` passes wrongly] → Same mitigation: `reacts` never passes a rule on its own.
- [A new kind of model failure isn't in the allowlist, so it stops the batch] → It's visible in the summary with its log. Add its pattern to the allowlist when it shows up.
- [Judge cost on the plan: one run per result, about 13 per game] → `--only` and the skip-if-evaluated rule keep reruns rare. The cost is recorded per result.
- **Calibration on Arkanoid (2026-12-04, task 6.2).** All 10 results were judged by Opus 5.5 for about $0.21–0.31 each, 15–20 rules met.
  - Opus 5: hand score 20, judge 20.
  - Sonnet 4.6: hand score 20, judge 19. Rule 13 fails because multi-ball spawns its two extra balls with `vx: 0, vy: 0` (lines 205–212; the angle it computes is never used), so they freeze. This was checked in the code: it's a real bug the hand score missed.
  - Haiku 4.5 scored lowest (15), which matches the owner's impression from playing it. Its failures (no devicePixelRatio, no delta time or anti-tunneling, no crack on tough bricks, no letters on capsules) are each specific and checkable.
  - **Found and fixed: a smoke-test artifact.** The first smoke test clicked to start the game. That moved the mouse, and both Sonnet games then let the mouse override the arrow keys, so the judge failed rule 5 citing `03-moved.png`. The smoke test now presses Space and Enter first and clicks only if the keys changed nothing, with a regression test (`test_keys_are_tried_before_any_click`).
  - **Known limit: run-to-run variance.** On the same Sonnet 4.6 game, the first judge run failed rule 12 (it said level 3 was impossible to clear) and passed rule 13. The second run, after the input fix, did the opposite. Borderline verdicts can flip between runs. That's why every verdict carries evidence, manual values win, and `--force --only` reruns one result. The owner still has to check level 3 by playing.
- **Partial evaluations give no score.** A `--no-judge` evaluation leaves most rules unknown. Its `rules_met` would read as a terrible score (2/20 in the first integration run). So `evaluation.toml` records `rules_unknown`, and the gallery only uses an automatic `rules_met` when it's 0.
- [Gallery rule change: a folder without a game file is now listed when it records a failure] → Only folders with a `failure` field qualify. Ordinary notes-only folders are still ignored.

## Migration Plan

No data migration. Existing Arkanoid results have no `evaluation.toml` and keep showing as they do now until `evaluate_game_results arkanoid` is run. Haiku 5.5's lost Pac-Man failure isn't reconstructed: with the new limit, `run_game_models pacman --batch b1` runs it again. Rolling back means removing the new code. Any `evaluation.toml` files left behind are simply ignored by the old gallery.
