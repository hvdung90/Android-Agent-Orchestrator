# Task Graph Advisor

The optional Python helper reads a plan and session and suggests one next task.
It supports the initial Task Graph work from the learning proposal approved on
15 December 2026. Its output is advice for the existing code owner.

## Using the helper

For `standard` or `governed`, add one `aao-task-graph` fenced block to the
existing implementation plan. See `examples/task-graph/implementation-plan.md`.
Keep the existing task descriptions and executable test steps. Each graph ID
identifies one acceptance-criterion task in that plan.

```bash
python3 scripts/task_graph.py --plan examples/task-graph/implementation-plan.md --validate
python3 scripts/task_graph.py --plan examples/task-graph/implementation-plan.md --session examples/task-graph/session.json
python3 scripts/task_graph.py --plan path/to/implementation-plan.md --session path/to/session.json
```

`--validate` returns the digest to bind session progress to this graph. After
reviewing scope, approval and actual progress, the code owner records the
optional `task_graph` block in the existing per-task session, as defined in
`refs/contracts-and-artifacts.md` under **Optional task graph**.

The supplied session is a minimal demonstration with fabricated evidence
references. It declares A complete and produces B as the single suggestion,
with both B and C listed as ready. It is not a replacement for a full live
session. Never copy its approvals or evidence into an actual task.

The advisor lists every ready task but suggests at most one, in plan order.
An active writer, unknown write access, exhausted declared budget, missing
approval or changed graph prevents a suggestion. A blocked task can leave an
independent task ready only after the code owner checks shared files and state.
`write_access: clear` records that check. It must be refreshed before use.

No graph in a Markdown plan returns `legacy_checklist`. Follow the existing
checklist order. Invalid explicit graphs return exit 2. Exit 0 means a valid
report, including a report that says `hold`. It never grants permission to edit.
FAST keeps its single-task workflow and does not use a graph.

## Limits and remaining work

By default, session values are declarations. Add `--repo` to opt into the
[delivery evidence review](delivery-review.md), which verifies planned local
JUnit checks before accepting declared completions as dependencies. Approval
and write-access values remain declarations. Neither mode acquires locks,
authenticates approvals, runs tests, writes progress or changes branches.
`evidence_verified` stays false for the overall delivery.
Changed graph content invalidates the progress binding, but unchanged graph
content does not prove code or approval is still current. Before use, run the
existing integrity reconciliation and check code/build freshness.

Completion requires evidence references in the session. In default mode,
references only locate evidence for the Dev to inspect. The opt-in mode also
uses planned `verification` bindings and session `check_records` mappings.
A task reopened to `pending` makes declared
descendant completions require review. Missing progress remains pending. A
crash after a test run never reconstructs completion from the log automatically.

The fix-round limit defaults to 2 (`refs/stage-contracts.md § Fix-round limit`).
Maintain `failed_fix_rounds` per task or per symptom in the session.
`retry_limit` can only tighten the limit; raising it needs the Dev's recorded
decision in `fix_round_limit` and `fix_round_limit_source`. A task at the limit
that is not in progress waits while independent tasks can still be suggested. Count
only a code fix followed by a real reproduction test that still fails for
the same symptom. Infrastructure failures do not increment this count.
The advisor checks declared counts but does not operate a retry loop.

`templates/pr-qc-handoff.md` provides a manual PR/QC draft. The optional
[local JUnit evidence runner](evidence-runner.md) now checks scoped source
freshness and exact testcase results. `delivery.py` connects those checks to
task advice and generates a local PR/QC draft. PR publication and durable
autonomous orchestration remain future work. The
[Android adapter](android-verification.md) now supports connected-test execution,
with real-device validation still blocked in the current host environment.
No Android runtime or pilot result has been measured here.

## Coverage of the proposal's eight scenarios

| Scenario | Current support |
|---|---|
| 01, missing blocker | Validation error identifies both IDs. |
| 02, cycle | Validation error reports the cycle path. |
| 03, multiple ready tasks | Lists all ready tasks, suggests at most one. |
| 04, plan approval missing (`standard` or `governed`) | Holds pending a declared plan approval. |
| 05, code changed after test | Evidence review with `--repo` holds declared completions whose scoped inputs changed. |
| 06, expected test absent from report | Evidence review compares exact test IDs and input scope against the plan. |
| 07, interrupted after test | `resume.py` reviews fresh evidence and explicit candidate pointers without promoting task state. Full integrity reconciliation remains required. |
| 08, retry limit | Simulates an explicitly configured limit using declared fix counts. |
