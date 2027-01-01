# Bug investigation

_Skill version: 6.3.0 — update this when SKILL.md bumps a minor or major version._

For every task that fixes a defect, in every mode. It adds no stage and no
approval; it says what Stages 0–7 must prove for a bug. Adapted from
[diagnosing-bugs](https://github.com/mattpocock/skills/tree/558baad362af1352fb24c7998d758ba15ed8d581/skills/engineering/diagnosing-bugs)
(MIT, Matt Pocock).

**No red run, no fix.** Do not change product code in the task's tree until one
command or one written procedure has been run and has shown the reported symptom.

**Wrong static value?** When the wrong text, colour or size is visible in the source
and the fix fits `resource-presentation` in `refs/compliance-policy.md § TDD exemption
table`, the red evidence is the file and line beside the expected value from the AC.
After the fix, record the same lookup plus that row's replacement evidence, and skip
steps 2–6.

Keep the record in `.project-orchestration/tasks/{task_id}/evidence/bug-record.md`
(§ Bug record). Update it as you go, so a resumed session does not test the same
idea twice.

## Steps

### 1 · Symptom (Stage 0–1)

Write what the user sees, what should happen, and the source of "should" (the
AC, a spec, or the last good version). Note build, variant, device, OS, account
state and data. Look up in code, Jira and logs what you can; ask only for the rest.

### 2 · Reproduce (try at Stage 1; required before the first fix in Stage 4)

Use the first row that shows what the user sees:

| Signal | Use when |
|---|---|
| JVM unit test | The wrong result itself comes from a ViewModel, mapper, repository or other logic |
| Robolectric, Espresso or Compose test, `scripts/android_verify.py` | Lifecycle, navigation, back stack, recreate |
| UI scenario (`refs/ui-testing.md`) | A flow across screens that the app's own tests do not cover |
| `adb` command plus a logcat filter | Crash, ANR, intent, deeplink, process death |
| Written manual steps, run by a named person | Nothing above reaches it |

- It must show **this** symptom, not another failure nearby. A test written from a
  suspected cause is a regression test, not the reproduction.
- Save the exact command or steps, the conditions and the output to
  `evidence/repro-before.txt`. Remove tokens and user data first. When the
  reproduction is one test, the record may point to its RED file instead.
- **Intermittent:** record failures / runs (for example `4 / 20`), never "sometimes".
  Raise the rate first: loop, rotate, kill the process, slow the network.
- **Performance or ANR:** the signal is a measured number with its threshold.
- A crash report, log or recording of this symptom that identifies the failing code
  counts as the red evidence when the bug cannot be triggered here. The result after
  the fix then stays NOT_RUN until someone runs the real case.

**Cannot reproduce?** Stop. Report what was tried and ask for a device or account that
shows it, a log or recording, or a build with extra logs. In `run_mode: auto`, follow
`docs/autonomous-mode.md § When the agent is stuck`. Never ship a guess as a fix.

### 3 · Shrink

Remove one input, step or setting at a time and run again. Keep only what the
symptom needs. Skip this when the reproduction is already one small test.

### 4 · Find the cause

If the red run already points at the faulty line, write that cause and the
evidence. Otherwise write 2–5 hypotheses, most likely first, before the first fix.
Each one needs a prediction that could prove it wrong: "if X is the cause, then
changing Y makes the symptom disappear".

- Test one hypothesis at a time and record the result, disproved ones included.
- Temporary logs and trial changes stay in a separate `git worktree`, at any stage.
  They never enter the task's tree, so they are not the fix, not a fix round, and do
  not touch Gate E.5 or the approval. A worktree starts from `HEAD`; to include
  unfinished edits, apply a `scripts/checkpoint.py` patch. Copy what you learn into
  the record, because the worktree is not saved with the task.
- Start every temporary log line with `AAO-DEBUG`. A debugger or one log at the
  boundary beats logging everything.
- The cause may change the scope. Check the escalation, governed and ADR triggers
  again before fixing. A cause outside the approved scope re-opens approval.

### 5 · Fix (Stage 4)

Turn the shrunk case into the regression test. Its failing run is the Gate E.5 RED
evidence. The test must fail for the cause you recorded; take the expected value
from the AC or spec, not from the current code.

If no automated test can reach the bug, only a row of `refs/compliance-policy.md
§ TDD exemption table` can replace RED. When no row fits, stop and report it: the Dev
takes over or changes the approach. A test that passes with the bug still present is
worse than none.

A failed fix round disproves something: update the record before the next round
(`refs/stage-contracts.md § Fix-round limit`).

### 6 · Prove it (Stage 5)

Run the **original** reproduction again, not only the regression test:
same command, same conditions as `repro-before.txt`. Save it to
`evidence/repro-after.txt`. When the original reproduction is itself the regression
test, the RED and GREEN files serve as both.

- **Intermittent:** zero failures in at least 3 ÷ the old failure rate runs (20 %
  before → 15 runs, 5 % → 60). Fewer clean runs are NOT_RUN with the count, never
  PASS. Only the full count clears the symptom from `failed_fix_rounds`.
- **Not run again** (no device, no account): report NOT_RUN with the owner of the
  check; the AC it covers stays open.
- Environment failures are BLOCKED, not a fix round.

| Result of the original case | What may happen next |
|---|---|
| PASS | Close as usual |
| FAIL | Back to step 4 as a failed fix round |
| NOT_RUN / BLOCKED, `run_mode: dev` | May close; `task-summary.md` and the PR draft name the open check and its owner, and the PR is not merge-ready until it passes |
| NOT_RUN / BLOCKED, `run_mode: auto` | Do not `push`; `ask` instead |

### 7 · Close (Stage 6–7)

- Stage 6 checks that the diff has no `AAO-DEBUG` line. One found there sends the task
  back to Stage 4, and the checks run again. Remove the worktrees you created.
- Copy cause, fix, before → after and what was not verified into `task-summary.md`
  and the suggested commit message.
- Look for the same mistake elsewhere. List what you find as follow-ups; do not
  widen the diff.

## Bug record

```markdown
# Bug record — <task_id>

- Symptom / expected (source):
- Conditions: build, variant, device, OS, account state, data
- Reproduction: <command or steps> → evidence/repro-before.txt
- Rate before: <failures / runs>
- Smallest case:

| # | Hypothesis | Prediction that could disprove it | Result | Evidence |
|---|---|---|---|---|

- Cause:
- Regression test: <test id, or why none can reach it>
- Original reproduction after the fix: PASS | FAIL | NOT_RUN | BLOCKED → evidence/repro-after.txt
- Rate after: <failures / runs>
- Not verified, and who checks it:
```
