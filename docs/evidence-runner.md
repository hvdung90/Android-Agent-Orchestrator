# Local JUnit evidence runner

`scripts/evidence.py` runs an explicitly supplied command and records its exit
code, Git HEAD, scoped source hashes, JUnit report fingerprints and log hash.
`verify` recalculates the result from the files. It ignores the stored result
claim. This implements local evidence checks for scenarios 05 and 06 in the
learning proposal. Optional [delivery review](delivery-review.md) connects
the results to task advice and a local PR/QC draft.

The optional [Android adapter](android-verification.md) adds device probes and
Gradle task discovery. Its runtime context is stored as a hashed attachment.

## First try with a synthetic fixture

Run from the AAO checkout with a readable Git HEAD. The following example runs
a Python fixture, which creates one synthetic passing testcase. It does not
exercise any Android behavior. Use a fresh record path for every attempt.

```bash
python3 scripts/evidence.py run --repo . \
  --input examples/evidence/demo.py \
  --report .project-orchestration/tasks/evidence-demo/evidence/TEST-SearchTest.xml \
  --record .project-orchestration/tasks/evidence-demo/evidence/run-01.json \
  --module demo --variant fixture --expect 'DemoSearchTest#backKeepsQuery' \
  -- python3 examples/evidence/demo.py \
  --report .project-orchestration/tasks/evidence-demo/evidence/TEST-SearchTest.xml

python3 scripts/evidence.py verify --repo . \
  --record .project-orchestration/tasks/evidence-demo/evidence/run-01.json \
  --module demo --variant fixture --expect 'DemoSearchTest#backKeepsQuery'
```

Both commands print a JSON result. Exit 0 means the scoped check passes, exit 1
means FAIL, NOT_RUN or BLOCKED, and exit 2 means invalid input or an unusable
record. `verify` writes nothing. `run` creates one JSON record and sibling
`.log`, captures stdout/stderr locally and never overwrites those attempt files.
The supplied command may modify its normal build and test outputs.

## Applying it to a discovered Android test command

1. Discover the actual module, variant, command, exact testcase name and XML
   output in the app repo. Confirm which AC the test covers.
2. Supply `--input` for every relevant source directory, test directory, XML
   resource, Gradle file, version catalog, wrapper and local configuration used
   by the test. Inputs are explicit repo-relative files or directories. Directory
   hashes include new untracked and ignored files and detect file deletion.
3. Supply each expected XML file with a separate `--report`, and each exact
   `classname#name` pair with a separate `--expect`. There are no implicit globs.
   Parameterized test names must match the XML exactly.
4. Use a new `--record` beneath the task's existing `evidence/` directory. Keep
   reports, log and record outside input scopes. Run the discovered command
   after `--`. The helper uses argument lists without a shell.
5. Before reporting to QC, run `verify` with the module, variant and tests from
   the approved plan. Link the record, report and log in the PR draft.

On `verify`, repeat `--input` for every planned scope entry to enforce an exact
scope match with the captured record. Without `--input`, standalone verification
checks freshness of the record's own scope only. Delivery review always supplies
the independent scope declared by the plan.

An old report must be refreshed by the command. An unchanged previous report
returns BLOCKED even if the process exits successfully. Gradle cached or
up-to-date output may therefore need a real rerun, for example the project's
supported `--rerun-tasks` option. The helper never deletes existing test reports.
It does not infer missing tests or approve a different test as a substitute.

## Result meanings

| Situation | Result |
|---|---|
| Command exit 0, refreshed reports, every expected testcase passes, scoped inputs unchanged | PASS |
| Nonzero exit, failed testcase or suite-level error | FAIL |
| Expected testcase missing or skipped | NOT_RUN |
| Inputs or HEAD changed during/after capture, or requested scope labels differ | NOT_RUN, with freshness marked stale for code/HEAD changes |
| Missing/malformed/oversized report, unchanged previous report, changed log, timeout, interruption or unavailable executable | BLOCKED unless an observed command/test failure also applies |

The result distinguishes current freshness from test outcome. A historical
failure on old source is not evidence that the current source has been tested.
All duplicate testcase occurrences are considered, so a later pass cannot hide
an earlier failure. UTF-8 JUnit reports are limited to 32 MiB each. Unsupported
XML entities, roots, symlinks and paths outside the repo are rejected.

## Boundaries

Evidence is limited to the declared inputs. Omitted shared code, environment
variables, SDKs, device state, backend behavior and external dependencies are
not fingerprinted. HEAD changes are conservatively treated as stale even if
the scoped files have identical contents. Before/after snapshots cannot detect
a source change that is completely reverted between snapshots.

Module and variant are caller-declared labels checked against the requested
verification context. They are not authenticated from Gradle or CI. The JUnit
test IDs and results are parsed from actual files. Choose the report paths and
input scope against the approved plan and discover real commands first.

The record includes a hash of the command argument list, without saving its
raw arguments. Supply credentials through the existing auth/environment
workflow. Logs can still contain command output with private data. Keep raw
logs local and redact them before sharing. No upload or message is sent.

Hashes detect ordinary source/report changes and inconsistent result claims.
When a capture requires attachments, the record's `attachment_hashes` are
rechecked alongside logs/reports. Missing or changed context artifacts block
verification. This does not authenticate the attachment's author or contents.
They do not authenticate a runner or prevent a writer from modifying both
the record and artifacts. This is local verification, with no trusted CI
import, signatures, execution sandbox, hook enforcement, autonomous recovery
or automatic Gate F/G decision. A killed runner can leave only a log. Such
an attempt has no usable record and must not be treated as PASS.
