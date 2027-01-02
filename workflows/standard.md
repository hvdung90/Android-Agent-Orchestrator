# STANDARD / GOVERNED workflow

_For `standard`, `governed`, and `fast` with `graph_impact ≥ medium`. Read `SKILL.md` first: modes, triggers, hard rules and what to read live there. Lines marked `fast` apply when a `fast` task runs here. `§` pointers mean that section only._

## Plan approval

`standard` and `governed` do not start Stage 4 until `implementation-plan.md` is approved. `fast` has no plan and no plan approval.

| Mode | Approver | How often |
|---|---|---|
| `standard` | The Dev who owns the task | Once per plan; no further stop between tasks |
| `governed` | Tech Lead or a delegated senior | Before Stage 4, plus any approval gate the plan names |

Record `plan_approval` in `session.json`: `approver`, `approved_at`, `ref` (the Jira comment or PR link holding the approval — a chat message alone does not count). The agent never approves on anyone's behalf. A change to the acceptance criteria or scope after approval re-opens it before work on the affected part continues; a typo or wording fix that changes no behaviour does not. A `standard` session already in Stage 4 without `plan_approval` (written before this rule) asks the Dev once, on resume.

## Waiting rules

The parent orchestrator must wait:
1. Before Stage 0: wait for Stage -1 result (including team docs conflict check when active).
2. Before Requirements: wait for required Clarification outputs if any trigger fires.
3. Before Design: wait for approval of requirements (`fast`: per `SKILL.md § FAST approval` — Jira-inherited or one-line scope confirmation).
4. Before Design: wait for approved or explicitly deferred ADR-lite when Stage 2.5 requires one.
5. Before Implementation: wait for approved requirements, decision gate result, design doc and executable `implementation-plan.md` when the mode requires them (`fast` requires neither), Android memo if Android-specific, chosen single code owner with branch set, and — in `standard` / `governed` — `plan_approval` from the Dev / Tech Lead (§ Plan approval).
6. **Gate E.5 — Test-first ready (before each task in Stage 4):** wait for failing test written + RED evidence recorded, or a recorded exemption from `refs/compliance-policy.md § TDD exemption table`. Per-task, not per-stage.
7. Before Close: wait for runtime evidence, graph update if needed, spec-compliance ✅, Karpathy diff review ✅, Independent Reviewer verdict in `standard` / `governed` (or `pending_pr_review` recorded), acceptance coverage check, and Stage 7 finalization.

---

## Stage -1 — Tooling Preflight

Auth and readiness before any task work. Load `refs/auth-bootstrap.md`, `refs/provisioning-preflight.md`, `refs/android-cli-compatibility.md`, and `refs/stage-contracts.md § Stage -1`. Scan for interrupted sessions first (`refs/stage-contracts.md § Resume rule`).

If `TEAM_DOCS_PATH` is set, load `refs/team-docs.md § Always-on rules` and the Stage -1 sections it names, and read only `active-tasks/<repo>/locks.json` (coordination mode) for conflict detection unless a conflict/write requires more.

## Stage 0 — Intake

Derive task id, source mode, task continuity, preliminary mode, and project/team policy. Load `refs/clarification-workflow.md § Source integrations`, `refs/stage-contracts.md § Stage 0`, and `refs/compliance-policy.md § Task isolation rule` (task id, shared paths).

Source mode: A = Jira/Figma/Confluence links present; B = local docs in `docs/ai/inputs/`; C = no links and no local docs — **the user's message is the task brief**. In any mode, block before Stage 1 only when the brief cannot yield a goal and at least one testable acceptance criterion; then ask the human for exactly the missing parts.

If team docs is active and `TEAM_DOCS_MODE: coordination` and this is a new task, write the team task file and planning locks via `refs/team-docs.md § Stage 0`. In `knowledge` mode, skip task file and lock writes.

## Stage 1 — Discovery

Read task sources, architecture map, relevant history metadata, and derive `change_type`, impact, and final `workflow_mode`. When a domain word is ambiguous, check `docs/ai/architecture/<domain>.md` § Terms and accepted ADRs before asking; record it in `domain_terms`. Load `refs/stage-contracts.md § Stage 1`, `refs/contracts-and-artifacts.md § context-pack.json`, `refs/contracts-and-artifacts.md § AI-authored artifact rules`, and `refs/compliance-policy.md § Autonomy policy` (when to ask the human); load `refs/sub-agents.md` when `graph_impact ≥ medium` or multi-module.

## Stage 1.5 — Clarification & Synthesis

Run only when clarification triggers fire; otherwise skip per policy. Load `refs/clarification-workflow.md` for triggers, worker sequence, Android docs lookup rules, and exit criteria.

## Stage 2 — Requirements

Write canonical requirements and stop for human approval (`fast`: inline requirements in `session.json` and the approval source from `SKILL.md § FAST approval`; never skip the approval itself). Load `refs/stage-contracts.md § Stage 2`, `refs/contracts-and-artifacts.md § requirements/<task>.md` for the schema, and `refs/contracts-and-artifacts.md § Gate D`.

## Stage 2.5 — Decision Gate / ADR-lite

ADR trigger check is mandatory in every mode. Load `refs/stage-contracts.md § Stage 2.5` for the triggers and `refs/contracts-and-artifacts.md § Decision Ownership`; when a trigger fires, also `refs/contracts-and-artifacts.md § ADR-NNNN-<slug>.md` `refs/contracts-and-artifacts.md § 4b`, `refs/contracts-and-artifacts.md § 4c` and `refs/contracts-and-artifacts.md § 4d`. Stop for human approval when ADR-lite is required.

## Stage 3 — Design split + Executable Plan

No product-code changes. Slice the work by checkable behaviour and map every AC to its test and evidence (`refs/contracts-and-artifacts.md § Slicing and expected results`). Produce `design/design-doc.md` only when its trigger is met, plus required planning artifacts, command/version snapshot, Kotlin/Android rule checklist when applicable, `implementation-plan.md`, `handoff.md`, code owner, branch, and `commit_policy`. In `fast`, Stage 3 only sets code owner, branch and `commit_policy` (no plan, design or handoff file; the whole change is one TDD task whose id is the `task_id`). Load `refs/stage-contracts.md § Stage 3`, `refs/contracts-and-artifacts.md § design-doc.md` (when its trigger is met), `refs/contracts-and-artifacts.md § implementation-plan.md`, `refs/contracts-and-artifacts.md § handoff.md`, `refs/contracts-and-artifacts.md § Kotlin / Android rule checklist` (Kotlin product code), `refs/contracts-and-artifacts.md § Gate E`, `refs/android-cli-compatibility.md`, and the playbook for the task type in `refs/playbooks.md`.

If team docs is active and `TEAM_DOCS_MODE: coordination`, reconcile `locks.json` to the final file list. In `knowledge` mode, skip this step.

`standard` / `governed` may opt into the **Optional task graph** contract in
`refs/contracts-and-artifacts.md § Optional task graph`. Validate the graph at Stage 3. At Stage 4,
`scripts/task_graph.py` can suggest one next task from declared session state.
Run the existing integrity, approval and lock checks first. The helper is
advisory-only. Its default mode reads declarations, and `--repo` verifies planned
local JUnit evidence. Neither mode authorizes edits. Legacy plans
keep checklist order; `fast` keeps its single task.

## Stage 4 — Implementation Lock with Android TDD

Single code owner. Gate E.5 RED evidence is mandatory per task before product code unless a row of `refs/compliance-policy.md § TDD exemption table` applies (that table is the only definition of exemptions and their AUTO-SKIP/CONFIRM-SKIP tier). The same failure gets at most 2 failed fix rounds, then the Dev decides (`refs/stage-contracts.md § Fix-round limit`). Load `refs/stage-contracts.md § Stage 4`, `refs/contracts-and-artifacts.md § Gate E.5`, `refs/compliance-policy.md § TDD exemption table`, and `refs/android-cli-compatibility.md` before Android Studio commands.

## Stage 5 — Verify

Optional local JUnit capture/verification uses `scripts/evidence.py`; see
`refs/contracts-and-artifacts.md § Optional local JUnit evidence`. Discover
actual commands and test IDs first. Its result is scoped evidence for the
existing gates, with no automatic session updates.

With planned verification bindings, `scripts/delivery.py` can generate a local
PR/QC draft from reverified results. The task advisor's optional `--repo` mode
uses those same bindings before accepting declared dependency completions.
See `docs/delivery-review.md`. Neither output establishes merge readiness.

For a UI flow that unit tests cannot reach, a UI scenario is optional: decide
with `refs/ui-testing.md` at planning and load it only then.

For connected device tests, optional `scripts/android_verify.py` probes a
selected serial and discovers the actual Gradle task before execution. Follow
`docs/android-verification.md` and record tool/server/device blockers honestly.

Run every check in the plan's acceptance map and write the results to `execution.md` § Acceptance results. Run Evidence Gate Matrix items for `change_type`; update Graphify when `graph_impact ≥ medium`. Load `refs/stage-contracts.md § Stage 5`, `refs/contracts-and-artifacts.md § Evidence Gate Matrix`, `refs/contracts-and-artifacts.md § Gate F`, `refs/contracts-and-artifacts.md § execution.md`, and `refs/android-cli-compatibility.md` for command support/fallbacks.

## Stage 6 — QA gate

Review diff, evidence, acceptance coverage, regression/security/performance closure, Kotlin/Android closure, and Karpathy/code-quality gate. Judge "does it do what was asked" and "is it built well" separately, in that order. In `standard` / `governed`, also run the **Independent Reviewer** — a new read-only sub-agent given only AC, plan, revisions/diff, evidence summary and the app's review checklist (`refs/sub-agents.md § Independent Reviewer`). It gives two verdicts, `spec` and `engineering`, and both must be clear; the implementing session's own review never counts as independent. Load `refs/stage-contracts.md § Stage 6` and `refs/contracts-and-artifacts.md § Gate G`; use `refs/android-cli-compatibility.md` before static-analysis IDE commands.

## Stage 7 — Docs / Decision Finalization

No product-code changes. Finalize ADR status, Task Changelog, Impact Closure, Kotlin/Android Rule Closure, `task-summary.md`, Artifact Integrity Check, and applicable Skill Drift Check. Load `refs/stage-contracts.md § Stage 7`, `refs/contracts-and-artifacts.md § execution.md`, `refs/contracts-and-artifacts.md § task-summary.md`, `refs/contracts-and-artifacts.md § Artifact Integrity Check`, and `refs/compliance-policy.md § Stage gate log`.

Turn blocking and major review findings into proposed checks in `task-summary.md` § Prevention (`refs/sub-agents.md § From finding to check`). Proposals only: rules change in their own PR.

If team docs is active, remove task locks from `locks.json` and archive the task file via `refs/team-docs.md § Stage 7`.

## Stage 8 — Retro (optional, non-blocking)

Optional, non-blocking, never reopens a complete Stage 7 task. Reflection only: when the Dev asks, draft the PR for a proposal from § Prevention of `task-summary.md`; never edit rules in the finished task. The telemetry record is written at Stage 7 or on abandonment (§ Telemetry).

---

## Telemetry

Every task keeps running counters in `session.json.telemetry` — paths and counts only, never content: each skill-pack file or section opened (`policy_reads`, re-reads included), each stop for a human (`human_interrupts`), mode upgrades, the first product-code edit, stages per model tier. At Stage 7 close, or when the Dev abandons the task (`refs/stage-contracts.md § Abandoning a task`), append one line to `.project-orchestration/memory/retro-log.jsonl` (`refs/contracts-and-artifacts.md § retro-log.jsonl`); a failed write is noted and never blocks the close. `scripts/pilot_report.py` turns these lines into the ADR-0001 pilot comparison (`docs/pilot/README.md`).

## Lanes

| Lane | Owns |
|---|---|
| Orchestrator | phase control, `docs/ai/**`, routing, synthesis, requirements, planning, final go/no-go |
| Android skills | platform guidance, migration notes, API pitfalls, compatibility advice |
| Android CLI | command discovery, runtime evidence, Android docs lookup, IDE/device commands |
| Graphify | graph build/query/update and architecture evidence |
| Karpathy | code-touching behavior and diff review |

## Sub-agents

Use sub-agents only as read-only/advisory workers. Load `refs/sub-agents.md` for worker catalog, activation rules, and YAML output contracts.

## Tool action rules

Load `refs/provisioning-preflight.md` for provisioning decisions. Load `refs/android-cli-compatibility.md` before using Android/Android Studio commands. Android skills are discovered with `android skills list --long` and `android skills find "<keyword>"` before adding. Graphify is read in Discovery, built only in approved provisioning modes, and updated in Verify when impact requires it. Karpathy principles apply even when no plugin is installed.

## Model routing

Claude Code only (ADR-0001). Two capability tiers — never a pinned model ID or a versioned model name, because those go stale and the developer chooses which models are available:

- **`default`** — the session's model, as selected by the developer. Every stage in every mode runs here unless the table says otherwise, including all code writing.
- **`deep-reasoning`** — the most capable model the developer has enabled. Only for the `governed` reasoning stages below, and only at a stage boundary: switching models mid-stage loses context and cache. If it is unavailable or the developer declines, stay on `default` and note it in `session.json.mode_reasons`.

| Stage | Task | Tier | Step-up |
|---|---|---|---|
| -1 Preflight | bash checks, cache reads | `default` | — |
| 0 Intake | classify, derive source mode | `default` | — |
| 1 Discovery | read sources, derive impact + `workflow_mode` | `default` | — |
| 1.5 Clarification | identify ambiguity, synthesize context-pack | `default` | — |
| 2 Requirements | write canonical requirements + acceptance criteria | `default` | `deep-reasoning` when `governed` |
| 2.5 ADR Decision | architectural trade-off, cross-repo impact | `default` | `deep-reasoning` when `governed` |
| 3 Design + Plan | design-doc, implementation-plan.md | `default` | `deep-reasoning` when `governed` |
| 4 Implementation | code, Android TDD | `default` | — |
| 5 Verify | run tests, check evidence gates | `default` | — |
| 6 QA gate | Karpathy diff, acceptance coverage, Independent Reviewer (new read-only context) | `default` | — |
| 7 Finalize | ADR status, task summary, archive | `default` | — |
| 8 Retro | reflection | `default` | — |

`fast` never steps up. Read-only sub-agents run on `default` too. Correctness is decided by the evidence gates, never by which model wrote the code.
