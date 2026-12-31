# Evidence review and PR/QC draft

`scripts/delivery.py` checks local evidence against the expectations in a task
graph and generates a draft for the Dev. It reads the existing plan/session
and writes its result only to stdout. It does not run tests, alter progress,
create a PR, post a message, or grant approval.

## Binding a check to evidence

In an optional `aao-task-graph/1` plan, each task can add `verification` keyed
by its existing check IDs. Define independent expectations before running the
check. Updating a binding changes the plan digest and requires reconciliation.

```json
{
  "id": "A",
  "ac": "AC-01",
  "blocked_by": [],
  "checks": ["search"],
  "verification": {
    "search": {
      "module": ":feature-search",
      "variant": "debug",
      "expected": ["SearchTest#backKeepsQuery"],
      "inputs": ["feature-search/src", "feature-search/build.gradle.kts"]
    }
  }
}
```

For the same task's entry in `session.task_graph.tasks`, add `check_records`
mapping each check to one repo-relative local evidence record. For example,
`"check_records": {"search": ".project-orchestration/tasks/SEARCH-42/evidence/run-01.json"}`.
Keep `evidence_refs` for completed tasks as required by the existing contract.
This mapping locates artifacts. It never supplies expected tests or results.

Input names must match the capture's declared input list exactly as a set.
A capture of only one file cannot satisfy a binding that expects its entire
source directory. List all relevant shared source/configuration in the plan.
The helper compares the declared scope and current file contents, but cannot
prove that the Dev selected all relevant dependencies.

## Commands

Use the existing evidence runner to capture actual test results first.
Then use either command below to read the plan, session and current artifacts.
Paths to plan/session are resolved from the calling directory, and evidence
record paths are relative to `--repo`.

```bash
python3 scripts/task_graph.py --plan path/to/implementation-plan.md \
  --session path/to/session.json --repo /absolute/path/to/app

python3 scripts/delivery.py --plan path/to/implementation-plan.md \
  --session path/to/session.json --repo /absolute/path/to/app
```

The first command prints task advice in JSON with verified completed-task IDs.
The second prints a Markdown PR/QC draft. Add `--format json` to inspect the
per-check results programmatically. Exit 0 means that a report was produced,
including a report that holds work. Exit 2 means invalid input. For a per-check
PASS exit code use `evidence.py verify` instead.

## FAST sessions

Omit `--plan`. The checks come from `session.json.fast_checks`
([format](resume-review.md#fast-sessions)); add an optional `ac` label to each
check so the draft maps it to the ticket's AC.

```bash
python3 scripts/delivery.py --repo /absolute/path/to/app --session path/to/session.json
```

The draft lists **Holds before handoff** instead of next-task advice, for example
`implementation_not_complete`, `approval_source_required`, `fix_limit_reached`, or
`completed_tasks_need_evidence_review` when evidence is stale, failed or missing.
"None found" covers only these checks. It is not merge readiness.

## Decisions

| Situation | Behavior |
|---|---|
| A is declared complete and all its planned checks have fresh passing records | A can satisfy a dependency. Existing approval and write-access holds still apply. |
| A is declared complete, but a binding/record is missing, failed or stale | Mark A for recheck and hold further task suggestions. Descendants cannot rely on A. |
| A is pending but its record passes | Display the passing check. Keep A pending until the code owner reconciles actual progress. |
| The graph digest changed or the session has no graph state | Do not read old progress as belonging to the new plan. Report checks as NOT_RUN pending reconciliation. |
| No `--repo` on the original task advisor | Preserve its original declaration-only behavior. |
| No task graph in a legacy Markdown plan | Preserve checklist order and manual evidence review. |

Every completed task must have all checks bound and passing in this opt-in
mode. A missing binding can represent a manual/device check. It requires
human review rather than silently disappearing from the result. Keep using
the existing workflow for manual evidence and approved exemptions. This local
helper does not implement substitutes for those gates.

The draft includes AC, check, current result, source revision, expected test
IDs, input scope and artifact paths. It lists remaining checks and the declared
independent-review status. Build ID, device behavior, actual QC priorities,
owners and rollback remain for the Dev to fill from the approved plan.
Local artifact paths must be shared through the team's approved location
before publishing a PR. The helper does not upload raw logs.

`evidence_verified` in task advice stays false because there is no verification
of the whole delivery. `verification_mode: local_junit` and
`verified_completed_tasks` describe the scoped local results. No output sets
merge readiness or updates session state automatically.
