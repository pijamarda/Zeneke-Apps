# Spec Delta

## MODIFIED Requirements

### Requirement: Existing results are kept unless forced
A selected run whose result folder already contains `index.html`, or a `meta.toml` recording a failed run, SHALL be skipped and reported as skipped. With `--force` it SHALL be run again, and its files SHALL be replaced only if the new run succeeds or, when the old result was itself a recorded failure, if the new run fails because of the model.

#### Scenario: Resuming an interrupted batch
- **WHEN** a batch of five stopped after three results and the same command is run again
- **THEN** the three existing results are skipped and only the remaining two are run

#### Scenario: Forced rerun fails
- **WHEN** `--force` is given for a model with a result and the new run fails
- **THEN** the old `index.html` and `meta.toml` are left unchanged

#### Scenario: Recorded failure is not retried by default
- **WHEN** a model's folder holds a recorded failure and the same batch is run again without `--force`
- **THEN** that model is skipped

### Requirement: Runs are measured under the same limits
Every run SHALL use the same output-token limit and per-run time limit, taken from `[defaults]` unless a run overrides them, and both SHALL be written to `meta.toml`. A run that hits the time limit SHALL be stopped and recorded as a model failure.

#### Scenario: Run times out
- **WHEN** a run exceeds its time limit
- **THEN** the agent process is stopped, the run is recorded as a failed result with the reason "time limit", and the batch continues

### Requirement: A failing runner stops the batch
If the runner fails for a reason outside the model's work, such as a usage limit, an authentication failure, an unknown model, a runner that cannot start, or any error not known to be caused by the model, the command SHALL report it, leave the library unchanged for that model, and not start the remaining runs. The command SHALL exit non-zero.

#### Scenario: Usage limit mid-batch
- **WHEN** the third of five runs fails because the plan's usage limit was reached
- **THEN** results one and two are kept, runs four and five are not started, and the summary says how to resume

#### Scenario: Unrecognised runner error
- **WHEN** a run ends with a runner error whose message matches no known model failure
- **THEN** it is treated as an infrastructure error and the batch stops

### Requirement: The command ends with a summary
After the last run, the command SHALL print one line per selected run: saved, recorded as broken, skipped, failed or contaminated, with API time and output tokens for saved and broken runs, the failure reason for broken runs, and the path of the kept log for broken, failed or contaminated runs. The command SHALL exit non-zero only when a run failed for an infrastructure reason or was contaminated.

#### Scenario: Mixed batch
- **WHEN** a batch saves two models, skips one and rejects one
- **THEN** the summary lists all four with their status

#### Scenario: Batch with a broken model
- **WHEN** a batch saves one model and records another as broken
- **THEN** the summary lists both, and the command exits zero

## ADDED Requirements

### Requirement: Model failures are recorded and the batch continues
When an accepted run fails because of the model (its response exceeded the output-token limit, it hit the time limit, or it delivered no HTML), the command SHALL write `<game>/<vendor>/<slug>/meta.toml` with `outcome = "broken"`, a `failure` reason, and the same measurements as a saved run, write no `index.html`, and go on with the next run.

#### Scenario: Output limit hit
- **WHEN** the first of two runs ends with "exceeded the 64000 output token maximum"
- **THEN** its folder gets a `meta.toml` with outcome broken, the reason and its token count, and the second run starts

#### Scenario: Contaminated run is not recorded
- **WHEN** a run is contaminated
- **THEN** no failure record is written and the batch stops, as before
