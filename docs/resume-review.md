# Interrupted task review and handoff

`scripts/resume.py` reviews one explicitly selected session against current
Git context and the existing local evidence bindings. It prints a report for
the code owner to reconcile. It never writes the session, changes a stage,
releases a lock, runs tests or chooses among multiple interrupted tasks.

## Reviewing a selected task

```bash
python3 scripts/resume.py --repo /absolute/path/to/app \
  --plan path/to/implementation-plan.md --session path/to/session.json
```

Add `--format json` for structured output. Exit 0 means a report was produced,
including a report with holds. Exit 2 means input or Git context could not be
read consistently. Neither exit grants permission to resume.

The report includes current HEAD/branch, tracked changes and untracked paths,
declared stage, per-task recovery actions, evidence pointers and holds. It
reads the stage numbers from the canonical table in `refs/stage-contracts.md`,
including 1.5 and 2.5. A branch mismatch, detached HEAD, missing stage identity
or incompatible stage number is reported for review. Existing approval,
budget, evidence and ownership holds remain visible.

## Interrupted after a check ran

If the session has a `check_records` pointer, the helper verifies that record
against the independent plan binding. If the pointer was not saved before
interruption, provide the known record explicitly.

```bash
python3 scripts/resume.py --repo /absolute/path/to/app \
  --plan path/to/implementation-plan.md --session path/to/session.json \
  --candidate A search .project-orchestration/tasks/SEARCH-42/evidence/run-01.json
```

Each `--candidate` accepts TASK, CHECK and repo-relative RECORD as separate
arguments. Repeat it for different checks. Candidates supplement only missing
or null pointers in the in-memory preview. They must identify an existing
task/check in a graph whose digest matches the selected session. Conflicting
or duplicate pointers are rejected. No filesystem scan guesses which attempt
is latest, and nothing is attached to the saved session automatically.

| Observed state | Action to review |
|---|---|
| In-progress task, all planned local checks pass | Review completion against actual code and remaining obligations. |
| Pending task, all checks pass | Review progress not yet recorded. Keep pending until reconciled. |
| Scoped source changed after test | Rerun affected checks. Preserve the historical record. |
| Only a log exists, or the record is corrupt/missing | Diagnose or capture a new attempt. Do not infer success from a log alone. |
| Complete task has stale, missing or failed evidence | Review the task and dependent completions. Keep the existing evidence-review hold. |
| Task or stage is blocked | Resolve the recorded blocker. A passing test does not clear it. |

## Checking stage outputs

Before resuming, the existing integrity reconciliation requires reviewing all
mandatory outputs and recorded skips for the chosen stage. Supply known
required output paths with repeated `--artifact` arguments to check their
presence as files. Paths are repo-relative, and symlinks are rejected.

The helper only checks the artifacts explicitly supplied. Its
`full_stage_integrity_verified` field is always false. It does not parse every
conditional `output_produces` rule, calculate a rollback stage, migrate legacy
sessions or decide whether a skip was authorized. Even when every supplied
path exists, the full stage review remains owed. Existing FAST and legacy
procedures continue to apply.

## Using the handoff

The Markdown output can be saved as a draft of the task's existing handoff.
Check the recorded code owner is no longer editing and reconcile branch,
partial outputs, scope, approval and evidence before making any session update.
Do not replay implementation steps simply because progress was not saved.
Passing local checks alone do not prove the implementation or stage is done.

Git paths are observed at review time. The session is a declaration and may
have moved on since interruption. Read-only observations are not an atomic
snapshot across concurrent writers. Recheck them after any further code change.
No lock acquisition, automatic completion, durable execution loop or Android
runtime testing is introduced by this helper.
