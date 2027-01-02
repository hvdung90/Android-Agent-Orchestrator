# PR and QC handoff draft

Use inline in the PR. For S, keep only the change, AC results and remaining
checks. For M/L, add impact and prioritized QC scenarios. The Dev fills or
confirms results against actual logs before publishing.

## Change and impact

- User-visible behavior and affected flows
- Base/head revision, uncommitted changes if present, build ID and variant
- Scope excluded and behavior that must remain unchanged

## Acceptance evidence

| AC and check | Result on current build | Build/revision | Evidence link | Remaining action and owner |
|---|---|---|---|---|
| Fill from approved AC | PASS / FAIL / NOT_RUN / BLOCKED | Exact build | Actual report/log/screenshot | Next check or blocker |

For this draft, PASS means that the named check ran successfully on the
stated inputs. Keep historical results separately. A stale PASS gives no
PASS for the current build. Record infrastructure blockers explicitly.
These reporting labels do not change Stage 5–6 or Gate F/G contracts.

For an optional local JUnit attempt, link the `evidence.py` record and actual
reports after running `verify` with the planned module, variant and exact test
IDs. State the input scope and any UI/device or CI checks still owed.

For a bound task graph, `scripts/delivery.py` generates this draft on stdout,
including source revision, test expectations and artifact paths. The Dev
completes impact, QC priorities and owners before sharing.

## QC and review

| Priority | Scenario and expected result | Device/account/data needed |
|---|---|---|
| P0/P1/P2 | From affected flows and approved test matrix | Known prerequisite |

- Independent review status, with the spec and engineering verdicts apart, and outstanding findings
- Manual checks still owed, responsible person and tracking reference
- For L, remaining risk and approved rollback plan
- Suggested commit message for the Dev
