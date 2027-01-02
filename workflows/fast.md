# FAST workflow

_For `workflow_mode = fast` with `graph_impact = low` (ref tier LIGHT). Follow this file instead of loading the full refs; open a ref only where a step below points to it. Decision record: `docs/decisions/0001-adaptive-workflow-pr8.md`._

FAST is for an isolated change with clear acceptance criteria: a UI or resource tweak, a single-file bug fix, an isolated logic fix — at most 2 files in one module. Everything that keeps the work safe still applies; only process paperwork is dropped.

_No Dev in the session (`scripts/auto_run.py mode` prints `auto`)? Also follow `SKILL.md § Run mode` and `docs/autonomous-mode.md § Rules for the agent`: `fast_checks` is required, and every "ask" below goes through `auto_run.py ask`._

## Safety invariants — never dropped

- No secret in context or output: never open `.agent-auth.yaml`; use `python3 templates/agent_auth.py status` / `exec` (`refs/auth-bootstrap.md`).
- One code owner writes files; helpers only read.
- No PASS without evidence: every Evidence Gate Matrix item for the `change_type` is collected or recorded as unavailable.
- ADR trigger check runs (step 4).
- RED before product code, then GREEN — unless the diff fits a row of `refs/compliance-policy.md § TDD exemption table`.
- Karpathy diff review before close.
- `session.json` state written at every stage (`stage_id` + `stage_reached`), and the team-docs lock check when `TEAM_DOCS_PATH` is set.
- Telemetry counters in `session.json.telemetry`: every skill-pack file or section you open (`policy_reads`, this file included), every stop for a human, mode upgrades, stages per model tier, the first product-code edit. Paths and counts only.

## Escalation triggers

Leave FAST — re-score as `standard` (an ADR trigger or a `SKILL.md § Governed triggers` item means `governed`) — as soon as the task or the diff touches any of these. Record the trigger in `session.json.mode_reasons` and `skip-log.json`, then continue with `workflows/standard.md` from the current stage; write the artifacts FAST had dropped for the stages already passed.

- Billing / in-app purchase
- Auth / OAuth / account
- Security / privacy / user data
- Database schema or migration
- Public API / shared module contract
- Release config (signing, build variants, ProGuard/R8, versioning)
- Manifest permissions, exported components, intent filters
- More than one module
- Unclear or untestable acceptance criteria
- Ads SDK / mediation
- Paywall / subscription UI
- App startup / SDK initialization
- Shared base library (BaseLib)
- Remote Config handling logic
- Deeplinks / push notifications

Also leave FAST when the change needs more than 2 files or more than 5 acceptance criteria, or reaches shared state or another feature. Remote Config key values and analytics events alone do not escalate. A behaviour change in a sensitive area goes straight to `governed` (`SKILL.md § Governed triggers`).

## Steps

### -1 · Preflight

```bash
bash templates/tooling-preflight.sh --cache-check   # cache_reusable: true → skip the full run
bash templates/tooling-preflight.sh --json          # otherwise
```

`.agent-auth.yaml` missing → `refs/auth-bootstrap.md § Step 1`. Scan `.project-orchestration/tasks/*/session.json` for an interrupted session; if there is one → `refs/stage-contracts.md § Resume rule`. After a full run (no reusable cache), write `tooling-cache.json` as in `refs/provisioning-preflight.md § Memory write`.

Write `.project-orchestration/reports/preflight.md`: `tooling_ready` from the script and the final `ready_for_stage_0` (= `tooling_ready` AND no task-level blocker). If `TEAM_DOCS_PATH` is set, read shared impacts and locks with `python3 templates/team_docs_sync.py read <TEAM_DOCS_PATH> <paths>` — never pull or rebase here; `lock_freshness: unknown` means no lock writes until the human agrees. What to read and when to stop on a conflict: `refs/team-docs.md § Always-on rules` and `refs/team-docs.md § Reads`.

### 0 · Intake

`task_id`: the Jira key, else a slug of the title, else the ISO date plus a short hash. Create `.project-orchestration/tasks/{task_id}/session.json` with `stage_id: "0_intake"`, `source_mode`, `task_brief` (the user's message as given), `brief_usable`, `preliminary_mode: "fast"`, `preliminary_ref_tier: "LIGHT"`, and the `preflight` block copied from `preflight.md`. If the brief has no goal or no testable acceptance criterion, stop and ask only for the missing parts.

If `TEAM_DOCS_PATH` is in coordination mode, write the team task file and the locks now, with `status: planning` for the files likely to change (`refs/team-docs.md § Stage 0`).

**Fixing a bug?** Load `refs/bug-investigation.md` now. It adds the reproduction before the first fix, the cause, and the original case run again in step 5; its § 6 says when the task may close.

### 1 · Discovery (inline)

Targeted look only: grep the symbols, the module and its existing tests; open the architecture map only if the impact is uncertain. Record in `session.json`: findings, `context` (affected files, `change_type`, `graph_impact`), `workflow_mode: "fast"`, `ref_tier: "LIGHT"`, `mode_reasons`. When a domain word can mean two things, check `docs/ai/architecture/<domain>.md` § Terms and accepted ADRs; still unclear → ask. Check the escalation triggers now and again whenever the diff grows.

### 2 · Approval (inline requirements)

Write a ≤ 40-line summary in `session.json`: goal, acceptance criteria (`AC-01`, … each with its expected result), out of scope. Then record `approval_source`:

- `jira:<KEY>@<updated-timestamp>` — when the Jira issue's AC are recorded with that revision, every AC is testable with its expected result stated in the issue, and no trigger fires. Do not stop.
- `scope_confirmation` — Mode B / C: ask the human to confirm the scope in one line.
- `human` — anything else.

Set `requirements_approved: true` only with a non-null `approval_source`. A scope change re-opens approval. Never change an AC or its expected result to match the code or a finding; only the human changes it.

### 2.5 · ADR trigger check

Ask: does the change touch a module boundary, navigation graph, public API or internal contract, persistence schema, DI graph, Gradle/AGP/Kotlin version, Compose/View migration, state ownership, background work, permissions, billing, auth, notifications, or broad test strategy? Any yes → `governed`; load `refs/stage-contracts.md § Stage 2.5`. Otherwise record `adr_required: false` with the reason.

### 3 · Owner and branch

Set `code_owner`, `assignee`, `branch`, `commit_policy` in `session.json` (default `no_commit`: the Dev commits; record a suggested commit message instead). No plan, design or handoff file: the whole change is one TDD task whose id is the `task_id`. If `TEAM_DOCS_PATH` is in coordination mode, match the Stage 0 locks to the final file list and raise them `planning` → `locked` (`refs/team-docs.md § Stage 3`).

### 4 · Implement with TDD

1. Write the smallest failing test; save the run to `.project-orchestration/tasks/{task_id}/evidence/red-<task_id>.txt`. It must fail for the right reason. The expected value comes from the AC or another source outside the code, never from what the code returns now; no source → ask. A refactor that keeps behaviour is a `pure-refactor` row: its proof is the same tests green before and after.
2. Write the minimum code to pass; save `green-<task_id>.txt`; run the module's tests.
3. The diff fits a `build-only` or `resource-presentation` row exactly → AUTO-SKIP RED/GREEN, log it, collect that row's replacement evidence. Any other row (`ui-pixel-tweak`, `manifest-config`, …) → ask the human first. Rows and scope rules: `refs/compliance-policy.md § TDD exemption table`.
4. No unrelated refactors or dependencies.
5. Same failure after 2 failed fix rounds → stop and ask the Dev. Count each round in `session.json.failed_fix_rounds` (`refs/stage-contracts.md § Fix-round limit`).

Optional: when the test is captured with `scripts/evidence.py`, record it in `session.json.fast_checks` before the first edit (`docs/resume-review.md § FAST sessions`), so an interrupted task resumes from the evidence instead of rerunning or asking again, and `scripts/delivery.py` can draft the PR handoff.

If interrupted, write `handoff.md` and the interrupt state before stopping.

### 5 · Verify

Collect the Evidence Gate Matrix items for the `change_type` (`refs/contracts-and-artifacts.md § Evidence Gate Matrix` — the table only, `read_section.py --top`; open a sub-section below it when its case applies: no device, Kotlin code, a missing tool, a security or performance check), plus Kotlin static analysis when Kotlin product code changed. Report each item as PASS, FAIL, NOT_RUN or BLOCKED with the evidence path; a tool that is not installed is recorded as unavailable, never as PASS.

### 6 · Diff review

Write `Spec: PASS | FAIL` and `Engineering: PASS | FAIL` in `task-summary.md`; one never makes up for the other. A FAIL goes back to step 4 and keeps the task open; a wrong or unclear AC goes to the Dev.

- **Spec** — every AC checked against its evidence; nothing missing, nothing outside scope.
- **Engineering** — Karpathy review of the diff: simplest change that meets the AC, no speculative code, tests assert behavior; plus the rows of the app's `docs/ai/review-checklist.md` (read at the base revision) that apply, when it exists.

No separate QA report in FAST.

### 7 · Close

Write `docs/ai/tasks/{task_id}/task-summary.md`: what changed, each AC → test or check → result → evidence (PASS only with evidence that shows it; else FAIL, NOT_RUN or BLOCKED with an owner), one line each for changelog, impact closure and Kotlin rule closure, follow-ups. A blocking or major finding that could come back gets one line under § Prevention: the test, lint rule or checklist row you propose (`refs/sub-agents.md § From finding to check`); never change shared rules in this task. A new domain term confirmed by the human, an approved ticket or an ADR → patch the domain doc's `## Terms` (`refs/contracts-and-artifacts.md § 4e`). Run the Artifact Integrity Check (`refs/contracts-and-artifacts.md § Artifact Integrity Check`). Release team-docs locks with `begin` → edit → `commit-push`. Append one telemetry line to `.project-orchestration/memory/retro-log.jsonl` (`refs/contracts-and-artifacts.md § retro-log.jsonl`; best-effort, never blocks). Set `stage_id: "7_docs_decision_finalization"`, `stage_status: complete`.

If the Dev abandons the task at any step, follow `refs/stage-contracts.md § Abandoning a task` instead.

## What FAST does not produce

`requirements/<task>.md`, `discovery/<task>.md`, `context-pack.json`, `clarification-brief.md`, `design-doc.md`, `implementation-plan.md`, the full Stage 6 QA report, and `handoff.md` unless the owner changes or Stage 4 is interrupted.
