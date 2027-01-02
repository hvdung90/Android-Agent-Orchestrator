# Stage Output Contracts

_Skill version: 6.6.0 — update this when SKILL.md bumps a minor or major version._

Each stage defines a typed contract: what it requires as input, what it must produce as output, and what state it writes to `session.json` on completion or interrupt.

**Resume rule:** At Stage -1, scan `.project-orchestration/tasks/*/session.json`. Any session with `stage_status = in_progress` was interrupted at its `stage_reached`; if more than one exists, list them all and let the human pick — never choose one silently. A session at the legacy path `.project-orchestration/memory/session.json` (pre-6.1.x) is reported as a legacy resume candidate and moved to `tasks/{task_id}/session.json` only after the human confirms the task id. Run the **Integrity reconciliation** check below before offering to resume. Offer to resume from `resume_entry_point`. If user declines, overwrite session and start fresh. In `run_mode: auto` there is nobody to pick: work only on the task the run was started for, `restore` its saved state first, and `ask` when the reconciliation finds a mismatch.

**Integrity reconciliation (mandatory before any resume offer — do not skip even when `stage_status = complete`):** `session.json` records what the agent *believes* happened; it is not proof the artifacts actually exist — a crash between writing `session.json` and writing the stage's output file, a manual deletion, or a failed git operation can all leave them out of sync. Trusting `stage_reached` blindly risks starting Stage 4 with no `handoff.md`, or closing Stage 6 against evidence that was never collected.

1. Take the declared `stage_id` and its position in § Stage order — `1.5_clarification` and `2.5_decision_gate` are steps of their own. A session without `stage_id` is a legacy session: derive it first (§ Legacy sessions).
2. Walk backward in § Stage order from that stage to `-1_tooling_preflight`, and for each stage in that range check its **MANDATORY** entries from this file's `output_produces` (for a `fast` session, first drop the outputs `fast` does not produce — `workflows/fast.md § What FAST does not produce`; they need no skip-log entry. Then skip AUTO-SKIP/CONFIRM-SKIP items already recorded in `skip-log.json` for that stage — those are legitimately absent; if `skip-log.json` does not exist, treat it as empty — lazy-create means a task with zero skips never writes the file).
3. Find the **highest stage N (by § Stage order) where every MANDATORY output for every stage from `-1_tooling_preflight` through `N` exists on disk.**
4. If `N` is the declared stage → integrity confirmed, proceed to offer resume normally.
5. If `N` is earlier than the declared stage → do **not** trust the declared stage. Tell the human what was found missing and offer resume from Stage `N`'s `resume_entry_point` instead. Steps 1–5 are **read-only**: only after the human chooses to resume *this* task, write the integrity-mismatch note to `skip-log.json` (`tier: VIOLATION`, `reason: "artifact missing for declared stage <stage_id>: <path>"`) and roll `session.json` `stage_id`/`stage_reached` back to `N`. Tasks the human does not pick are left untouched.
6. Never silently proceed as if a stage is complete when its mandatory artifact is absent — this check exists specifically to catch that case before it corrupts a later gate (e.g. Stage 4 starting without `implementation-plan.md`, or Stage 6 closing without `execution.md` evidence).

**Interrupt safety:** On any unrecoverable error or user interruption, write the current stage's interrupt state to the task's `session.json` before stopping. Never leave `session.json` in an inconsistent state.

**Stage -1 exception (no task yet):** Stage -1 runs before `task_id` exists, so its state — complete or interrupted, plus every Stage -1 finding later stages need (`ready_for_stage_0`, blockers, `team_docs.conflict_check`, `team_docs.legacy_lock_index`) — is written to `.project-orchestration/reports/preflight.md § Stage -1 state`. Stage 0 copies those fields into the `session.json` it creates (`preflight` block).

**Resume scans are read-only:** looking for interrupted tasks never modifies their `session.json`. If the human resumes a task, Stage -1 results for this run stay in `preflight.md`; the resumed session only gains a `preflight` block (`ran_at`, `ready_for_stage_0`, `report: .project-orchestration/reports/preflight.md`). Its `stage_reached`, `stage_status`, `blocker`, and approvals are left exactly as they were until the resumed stage itself writes them.

**Optional interrupted-task review:** after a session is explicitly selected,
`scripts/resume.py` can produce a read-only handoff review using the graph,
planned local evidence and current Git context (`fast`: the session's optional
`fast_checks`, no plan). It compares stage ID/number
with the table below and checks only artifact paths explicitly supplied.
Its `full_stage_integrity_verified` is always false. The mandatory integrity
reconciliation above remains required. Candidate record pointers supplied
for a missing session pointer are preview-only. No stage rollback, legacy
migration, ownership change or completion is performed. See `docs/resume-review.md`.

### Stage order

`stage_id` is the canonical position of a task; `stage_reached` is kept as a readable number and must match this table. Every `state_on_complete` / `state_on_interrupt` below writes both.

| order | `stage_id` | `stage_reached` |
|---|---|---|
| 0 | `-1_tooling_preflight` | -1 |
| 1 | `0_intake` | 0 |
| 2 | `1_discovery` | 1 |
| 3 | `1.5_clarification` | 1.5 |
| 4 | `2_requirements` | 2 |
| 5 | `2.5_decision_gate` | 2.5 |
| 6 | `3_design` | 3 |
| 7 | `4_implementation` | 4 |
| 8 | `5_verify` | 5 |
| 9 | `6_qa_gate` | 6 |
| 10 | `7_docs_decision_finalization` | 7 |

A stage skipped by policy (e.g. 1.5 or 2.5 recorded as AUTO-SKIP / CONFIRM-SKIP in `skip-log.json`) counts as passed for reconciliation; it never becomes the task's `stage_id` — `stage_id` always names the last stage that actually ran.

**Next stage** (resume and continuation): with `stage_status: in_progress`, resume `stage_id` itself at its `resume_entry_point`; with `stage_status: complete`, continue at the first stage after `stage_id` in this table that is not recorded as skipped in `skip-log.json`. Example: `1_discovery` complete + Clarification skipped → `2_requirements`.

### Fast-mode inputs

`fast` keeps requirements, context and discovery inline (`refs/contracts-and-artifacts.md § Artifact budget`). Wherever an `input_requires` below names `requirements/<task>.md`, `context-pack.json` or `discovery/<task>.md`, a `fast` task reads the inline equivalent in `session.json` (requirements summary, `context`, discovery findings). Where it names `implementation-plan.md`, a `fast` task has exactly one TDD task whose id is the `task_id`. `handoff.md` and `design-doc.md` are read only if they exist. Stage 1.5 inputs never apply to `fast` (Clarification is AUTO-SKIP there).

### Legacy sessions (no `stage_id`)

Sessions written before `stage_id` existed are migrated **on resume only**, never during the scan:

- `stage_reached` other than `1` → the matching `stage_id` from § Stage order.
- `stage_reached: 1` is ambiguous (older contracts wrote `1` for both Discovery and Clarification):
  - `docs/ai/tasks/{task_id}/clarification/clarification-brief.md` exists → `1.5_clarification` (same `stage_status`);
  - else `skip-log.json` records the Clarification skip → `1_discovery`, `stage_status: complete` (1.5 counts as passed; § Stage order **Next stage** resolves to `2_requirements`);
  - else `stage_status: complete` → `1_discovery`;
  - else (`in_progress`, no brief) → still ambiguous: show the human both resume points (re-run the failed source reader, or re-run the blocked clarification worker) and let them choose.
- A legacy `workflow_mode: micro` (or `preliminary_mode: micro`) is read as `fast` (ADR-0001).
- Write the derived `stage_id` (and `stage_reached: 1.5` where it applies) only after the human confirms resuming that task.


---

## Stage -1 — Tooling Preflight

```yaml
stage: "-1_tooling_preflight"

input_requires:
  - git working directory accessible
  - .agent-auth.yaml (auto-created if missing)

guard_conditions:
  - Cache check: run `tooling-preflight.sh --cache-check`; only if cache.cache_reusable is true
      (TTL valid AND HEAD readable AND graph_commit == HEAD)
      → skip the full script, load cached values, state_on_complete immediately

output_produces:
  - .project-orchestration/reports/preflight.md                    ← GLOBAL
  - .project-orchestration/memory/tooling-cache.json               ← GLOBAL
  - if TEAM_DOCS_PATH active [both modes]: read <TEAM_DOCS_PATH>/active-tasks/shared/README.md (Cross-repo Impacts); ADRs/README.md scanned for relevant_adrs when workflow_mode ≥ standard
  - if TEAM_DOCS_PATH active [C only]: conflict check read from <TEAM_DOCS_PATH>/active-tasks/<repo>/locks.json on the fetched upstream ref (or treated missing as empty); fetch failure → conflict_check: unknown
  - if TEAM_DOCS_PATH active: docs checkout left untouched (`team_docs_sync.py read`: fetch + read from upstream ref only; no_upstream or fetch_failed → lock data unknown)
  - .project-orchestration/status.json (initialized if missing)    ← GLOBAL
  # No task session.json is written here: task_id does not exist until Stage 0, which creates it.
  # Stage -1 outcome is evidenced by reports/preflight.md (`ready_for_stage_0`) and tooling-cache.json.
  - context fields: tooling_readiness, auth_status, provisioning_mode, blockers, architecture_map_staleness
  # skip-log.json is NOT pre-created here — lazy: created only on first skip entry

state_on_complete:            # Stage 0 copies this into the session it creates (preflight block)
  stage_id: "-1_tooling_preflight"
  persisted_to: .project-orchestration/reports/preflight.md   # § Stage -1 state — no task_id yet
  stage_reached: -1
  stage_status: complete
  blocker: null

state_on_interrupt:
  stage_id: "-1_tooling_preflight"
  persisted_to: .project-orchestration/reports/preflight.md   # § Stage -1 state — never a task session.json
  stage_reached: -1
  stage_status: in_progress
  blocker: "<which preflight check failed or timed out>"

resume_entry_point: "re-run bash templates/tooling-preflight.sh from scratch (idempotent)"
```

---

## Stage 0 — Intake

```yaml
stage: "0_intake"

input_requires:
  - .project-orchestration/reports/preflight.md (stage -1 complete)
  - user task description (Jira URL / Figma URL / plain text)

guard_conditions:
  - preflight.md Summary must have ready_for_stage_0: true — the only Stage 0 gate, written by the agent as tooling_ready (from `tooling-preflight.sh --json`) AND the task-level blocking rules
  - if preflight has blocking gaps → show gaps, ask user to resolve before continuing
  - Task History Relevance Gate runs before source mode is finalized:
      default full-history behavior: skipped
      metadata scan only when continuation signals or possible overlap exist
      full history read only when explicit_continuation=true OR overlap_score>=medium

output_produces:
  - .project-orchestration/tasks/{task_id}/session.json (task_id, source_mode, started_at)
  - session.json `preflight` block copied from reports/preflight.md § Stage -1 state: ran_at, ready_for_stage_0, blockers, team_docs.conflict_check, team_docs.legacy_lock_index
  - if TEAM_DOCS_PATH active and coordination mode and starting a new task: <TEAM_DOCS_PATH>/active-tasks/<repo>/locks.json appended with planning locks  [C]
  - if TEAM_DOCS_PATH active and coordination mode and starting a new task: team task markdown + board rows updated for human visibility  [C]
  - link list recorded (Jira, Figma, Confluence URLs if provided)
  - session.json task_brief: the user's task message as given (every mode; the only source in Mode C)
  - session.json telemetry initialized (policy_reads, human_interrupts, mode_upgrades, first_patch_at, model_tiers); every later stage appends to it — paths and counts only
  - session.json brief_usable: true | false — true when the brief (plus links/docs) yields a goal and at least one testable acceptance criterion; false → interrupt with a blocker naming the missing parts
  - task_continuity: "new | continuation | unknown"
  - history_scan:
      performed: true | false
      mode: "skipped | metadata-only | full"
      matched_tasks: []
      overlap_score: "none | low | medium | high"
      explicit_continuation: true | false
      decision: "skip | read_full | ask_human"
  - preliminary_ref_tier (LIGHT / MEDIUM / HEAVY / FULL) from preliminary_mode + source_mode, graph_impact assumed low until Stage 1 (SKILL.md § What to read)
  - preliminary_mode (fast / standard / governed) derived from task description and link presence

state_on_complete:
  stage_id: "0_intake"
  stage_reached: 0
  stage_status: complete
  source_mode: "A | B | C"
  task_continuity: "new | continuation | unknown"
  preliminary_mode: "fast | standard | governed"
  preliminary_ref_tier: "LIGHT | MEDIUM | HEAVY | FULL"
  blocker: null
  # status.json updated: entry added or refreshed for this task_id

state_on_interrupt:
  stage_id: "0_intake"
  stage_reached: 0
  stage_status: in_progress
  blocker: "awaiting user to provide task description, source links, or task-history clarification"

resume_entry_point: "re-ask user for missing source links or task-history clarification; source_mode/history_scan already derived if available"
```

---

## Stage 1 — Discovery

```yaml
stage: "1_discovery"

input_requires:
  - session.json stage_reached >= 0
  - .project-orchestration/reports/preflight.md
  - source input per source_mode:
      A = Jira / Figma / Confluence links recorded at Stage 0
      B = docs/ai/inputs/
      C = session.json task_brief (the user's message recorded at Stage 0; no links or local docs needed)
  - matched task history docs only when session.json history_scan.decision = read_full

guard_conditions:
  - active architecture-map output read if graph exists (.understand-anything/knowledge-graph.json or graphify-out/GRAPH_REPORT.md)
  - source readers run per source_mode (A: Jira+Confluence+Figma; B: Doc Reader; C: user message only)
  - if history_scan.decision = read_full: read matched task task-summary.md first when present, then requirements, ADRs, design, and execution report only as needed before synthesis
  - if history_scan.decision = ask_human: block before Discovery until user confirms continuation vs independent task

output_produces:
  - docs/ai/tasks/{task_id}/discovery/<task>.md  (raw discovery notes; AUTO-SKIP when workflow_mode = fast — findings recorded inline in session.json instead)
  - docs/ai/tasks/{task_id}/clarification/context-pack.json (partial — sources, graph_path, graph_impact, change_type, history_context if read; AUTO-SKIP when workflow_mode = fast — content inlined into session.json["context"] instead)
  - domain_terms in context-pack when a word in the brief can mean two things: look it up in docs/ai/architecture/<domain>.md § Terms, then accepted ADRs, then the code; still unclear → a Stage 1.5 question, never a guess
  - impact_assessment, regression_test_matrix, quality_gate_plan, follow_up_watchlist drafted in context-pack for code-touching tasks
  - module_impact_chain populated if graph_impact >= medium (Gradle Module Impact Analyzer)
  - .project-orchestration/tasks/{task_id}/skip-log.json appended if Gradle Module Impact Analyzer auto-skipped
  - workflow_mode (fast / standard / governed) finalized after checking SKILL.md § Escalation triggers; complexity_score and risk_score computed after all sources read
  - ref_tier finalized (LIGHT / MEDIUM / HEAVY / FULL) from workflow_mode + source_mode + graph_impact per SKILL.md § What to read; if it is higher than preliminary_ref_tier, load the added refs before the next stage
  - mode_reasons list written to context-pack.json
  - session.json updated: workflow_mode, complexity_score, risk_score, mode_reasons set

state_on_complete:
  stage_id: "1_discovery"
  stage_reached: 1
  stage_status: complete
  workflow_mode: "fast | standard | governed"
  complexity_score: <1-10>
  risk_score: <1-10>
  ref_tier: "LIGHT | MEDIUM | HEAVY | FULL"
  blocker: null

state_on_interrupt:
  stage_id: "1_discovery"
  stage_reached: 1
  stage_status: in_progress
  blocker: "<which source reader failed or which auth token was missing>"
  partial_outputs:
    - "docs/ai/tasks/{task_id}/discovery/<task>.md (partial — safe to re-read)"

resume_entry_point: "re-run failed source reader; previously successful readers are already in discovery notes"
```

---

## Stage 1.5 — Clarification & Synthesis

```yaml
stage: "1.5_clarification"

input_requires:
  - docs/ai/tasks/{task_id}/discovery/<task>.md (stage 1 complete)
  - context-pack.json (partial — graph_impact, sources populated)

guard_conditions:
  - skip if ALL: docs detailed, acceptance criteria testable, no conflicts, isolated change surface
  - run if ANY trigger from refs/clarification-workflow.md § Trigger conditions fires

output_produces:
  - docs/ai/tasks/{task_id}/clarification/context-pack.json (complete)
  - docs/ai/tasks/{task_id}/clarification/clarification-brief.md
  - clarity_score written to context-pack.json
  - impact_assessment / regression_test_matrix / quality_gate_plan / follow_up_watchlist finalized or explicitly omitted as not_applicable
  - module_impact_chain finalized (Gradle Module Impact Analyzer may refine graph_impact here)
  - change_type finalized
  - .project-orchestration/tasks/{task_id}/skip-log.json appended if Stage 1.5 was auto-skipped or confirm-skipped
  - NOTE: workflow_mode is NOT set here — it was finalized at end of Stage 1; Stage 1.5 reads it, never writes it

state_on_complete:
  stage_id: "1.5_clarification"
  stage_reached: 1.5
  stage_status: complete
  clarity_score: <0-10>
  blocker: null                 # null = clarity sufficient to proceed

state_on_interrupt:
  stage_id: "1.5_clarification"
  stage_reached: 1.5
  stage_status: in_progress
  blocker: "clarification blocked: <missing info item or unresolved conflict description>"
  partial_outputs:
    - "docs/ai/tasks/{task_id}/clarification/context-pack.json (partial)"

resume_entry_point: "re-run blocked analysis worker; other workers' outputs already in context-pack"
```

---

## Stage 2 — Requirements

```yaml
stage: "2_requirements"

input_requires:
  - docs/ai/tasks/{task_id}/clarification/context-pack.json (clarity_score sufficient, outcome: ready); fast: session.json["context"]
  - clarification-brief.md only when Stage 1.5 ran (not when it was skipped, e.g. in fast)

guard_conditions:
  - outcome must be "ready" (not "blocked" or "research-loop")
  - if outcome = blocked → escalate to user before proceeding

output_produces:
  - docs/ai/tasks/{task_id}/requirements/<task>.md (canonical requirements doc; when workflow_mode = fast, a ≤ 40-line inline summary written to session.json substitutes for this file — AUTO-SKIP the file, never the content)
  - requirements artifact header, Affected Areas checklist, Decision Triggers section, Impact / Regression section (fast: same substance, inline)
  - .project-orchestration/tasks/{task_id}/session.json: requirements_approved → false (pending), approval_source → null

approval_gate:
  - STOP after producing requirements doc (or inline summary, for fast)
  - Do not proceed to Stage 3 until approval is recorded — this gate is never skipped; only the artifact form and, in fast, the approval source change
  - approval_source: human (standard / governed, and fast when no Jira-inherited condition holds)
  - approval_source: jira:<KEY>@<updated-timestamp> — fast only, when every SKILL.md § FAST approval condition holds (Jira AC recorded with source + revision, all AC testable, no escalation trigger); the agent does not stop, it records the source
  - approval_source: scope_confirmation — fast only, Mode B / C: one-line scope confirmation from the human
  - any scope change after approval → requirements_approved: false, ask again
  - session.json: requirements_approved: true written only together with a non-null approval_source

state_on_complete:
  stage_id: "2_requirements"
  stage_reached: 2
  stage_status: complete
  requirements_approved: true
  approval_source: "human | jira:<KEY>@<updated-timestamp> | scope_confirmation"
  blocker: null

state_on_interrupt:
  stage_id: "2_requirements"
  stage_reached: 2
  stage_status: in_progress
  blocker: "waiting for approval of requirements (file, or inline summary in fast)"

resume_entry_point: "requirements doc already exists; re-present to user and await approval"
```

---

## Stage 2.5 — Decision Gate / ADR-lite

```yaml
stage: "2.5_decision_gate"

input_requires:
  - docs/ai/tasks/{task_id}/requirements/<task>.md (requirements_approved: true; fast: inline summary — § Fast-mode inputs)
  - docs/ai/tasks/{task_id}/clarification/context-pack.json (fast: session.json["context"])
  - refs/contracts-and-artifacts.md: ADR trigger list + Decision Ownership matrix
  - docs/ai/decisions/README.md (read for duplicate-ADR check; auto-create if missing and a trigger fires)

guard_conditions:
  - evaluate ADR triggers: module boundary, navigation graph, public API/internal contract,
    persistence schema, DI graph, Gradle/AGP/Kotlin version, Compose/View migration,
    state ownership, background work, permissions, billing, auth, notifications,
    broad test strategy
  - if any trigger fires: check docs/ai/decisions/README.md for an existing covering Accepted ADR first
  - if a covering ADR exists and is still valid: link to it, adr_required: false, reason: "covered by ADR-NNNN"
  - if a covering ADR exists but decision changed: create new ADR with supersedes: ADR-NNNN
  - if no covering ADR: create Proposed ADR-lite (numbered per § 4c) and stop for human approval
  - if no trigger fires: record adr_required: false and reason

output_produces:
  - docs/ai/decisions/ADR-NNNN-<slug>.md (GLOBAL, if required)
  - docs/ai/decisions/README.md (index row added for the new ADR)
  - .project-orchestration/tasks/{task_id}/session.json:
      adr_required: true | false
      adr_status: "proposed | accepted | deferred | superseded | not_required"
      decision_record: "<path or null>"
  - .project-orchestration/tasks/{task_id}/skip-log.json appended if ADR-lite not required

approval_gate:
  - STOP when ADR status is Proposed
  - Do not proceed to Stage 3 until human approves or explicitly defers the ADR

state_on_complete:
  stage_id: "2.5_decision_gate"
  stage_reached: 2.5
  stage_status: complete
  adr_required: true | false
  adr_status: "accepted | deferred | not_required"
  blocker: null

state_on_interrupt:
  stage_id: "2.5_decision_gate"
  stage_reached: 2.5
  stage_status: in_progress
  blocker: "waiting for human approval/deferral of ADR-lite"
  partial_outputs:
    - "docs/ai/decisions/ADR-NNNN-<slug>.md (Proposed, GLOBAL)"

resume_entry_point: "ADR decision already exists; re-present Proposed ADR and await approval/deferral"
```

---

## Stage 3 — Design Split

For an opt-in `aao-task-graph/1` plan, validate with `scripts/task_graph.py
--plan <plan> --validate`. Follow **Optional task graph** in
`refs/contracts-and-artifacts.md` for dependency and session fields. Legacy
checklists and `fast` are unchanged.

```yaml
stage: "3_design"

input_requires:
  - docs/ai/tasks/{task_id}/requirements/<task>.md (requirements_approved: true)
  - context-pack.json (module_impact_chain, change_type available)
  - session.json: adr_status is accepted | deferred | not_required

guard_conditions:
  - requirements_approved must be true in session.json
  - decision gate must be complete
  - no product-code changes allowed in this stage

output_produces:
  - docs/ai/tasks/{task_id}/design/design-doc.md (design doc; MANDATORY when workflow_mode = governed OR graph_impact >= medium OR ADR-lite was triggered; otherwise AUTO-SKIP)
  - docs/ai/tasks/{task_id}/planning/<task>.md (planning doc; AUTO-SKIP when workflow_mode = fast)
  - docs/ai/tasks/{task_id}/planning/implementation-plan.md (executable TDD plan; MANDATORY in standard / governed — no placeholders; one task per checkable behaviour; acceptance map AC → expected result and source → test → evidence; includes regression/security/performance checks. AUTO-SKIP in fast: the whole change is one TDD task with id = task_id)
  - kotlin_android_versions and kotlin_android_rule_checklist written to context-pack / implementation-plan when Kotlin product code is touched
  - docs/ai/tasks/{task_id}/android-memo/<task>.md (Android skills memo, if Android-specific — auto-skip written to skip-log if omitted)
  - docs/ai/tasks/{task_id}/handoff.md (generated when code_owner is confirmed; MANDATORY in standard / governed. AUTO-SKIP in fast unless the code owner changes)
  - .project-orchestration/tasks/{task_id}/session.json: plan_approval recorded in standard / governed before Stage 4 (workflows/standard.md § Plan approval); fast: not applicable
  - .project-orchestration/tasks/{task_id}/session.json: code_owner, assignee, branch, commit_policy set (default no_commit — the Dev commits; per_task / single_commit only on the Dev's explicit request — refs/contracts-and-artifacts.md § Commit policy)
  - .project-orchestration/status.json: entry updated (stage_reached: 3, assignee, branch)
  - if TEAM_DOCS_PATH active and coordination mode: <TEAM_DOCS_PATH>/active-tasks/<repo>/locks.json reconciled to final file list, status: locked  [C]

state_on_complete:
  stage_id: "3_design"
  stage_reached: 3
  stage_status: complete
  code_owner: "<agent-name>"
  assignee: "<dev-name | agent-name>"
  branch: "<branch name>"
  blocker: null

state_on_interrupt:
  stage_id: "3_design"
  stage_reached: 3
  stage_status: in_progress
  blocker: "<required design-doc incomplete or code_owner not yet selected>"
  partial_outputs:
    - "docs/ai/tasks/{task_id}/design/design-doc.md (partial, only when trigger met)"

resume_entry_point: "resume writing required design-doc if trigger met; if code_owner missing, derive from design scope or implementation-plan scope; regenerate handoff.md after code_owner is confirmed"
```

---

## Stage 4 — Implementation Lock

For an opted-in graph, reconcile real artifacts, current code, approval and
write access before reading advice from `scripts/task_graph.py`. A suggestion
is advisory-only. Keep one code owner and the existing Gate E.5 test-first
requirements. Plan changes require reconciliation before reusing progress.

```yaml
stage: "4_implementation"

input_requires:
  - docs/ai/tasks/{task_id}/design/design-doc.md (stage 3 complete, only when design-doc trigger was met)
  - docs/ai/tasks/{task_id}/planning/<task>.md (if not auto-skipped by mode)
  - docs/ai/tasks/{task_id}/planning/implementation-plan.md (exists, no placeholders; fast: none — one TDD task, id = task_id, § Fast-mode inputs)
  - session.json: code_owner set, requirements_approved: true
  - session.json: plan_approval set when workflow_mode is standard (approved once by the Dev) or governed (Tech Lead / delegated senior); fast: not applicable (workflows/standard.md § Plan approval)
  - session.json: adr_status is accepted | deferred | not_required
  - context-pack.json: module_impact_chain (for build scope awareness)

guard_conditions:
  - exactly one code owner — all other lanes advisory only
  - Karpathy guidelines applied to every code change
  - screenshot_before captured BEFORE first code change (if change_type includes ui_change)
  - Gate E.5 enforced per task: RED evidence must exist before any product code for that task, unless a row of refs/compliance-policy.md § TDD exemption table applies (recorded in skip-log.json with its replacement evidence)
  - Fix-round limit (below) not reached for any open symptom
  - defect fix: evidence/bug-record.md names the red evidence and the cause before the first fix (refs/bug-investigation.md)

output_produces:
  - product code changes (owned by code_owner)
  - evidence/screen_before.png (if change_type: ui_change — captured before first edit)
  - evidence/red-<task-id>.txt per task (RED test run output — MANDATORY before product code)
  - evidence/green-<task-id>.txt per task (GREEN test run output — MANDATORY after implementation)
  - defect fix: evidence/bug-record.md and the red evidence it names (repro-before.txt or the RED file)
  - spec-compliance review record per task (in execution.md or inline comment)
  - quality review (Karpathy) record per task
  - Kotlin / Android official-rule checklist review per task when Kotlin product code changed
  - regression/security/performance check status per task when declared in quality_gate_plan
  - .project-orchestration/status.json: entry updated (stage_reached: 4)

state_on_complete:
  stage_id: "4_implementation"
  stage_reached: 4
  stage_status: complete
  tdd_evidence_complete: true   # every task has red + green evidence, or a recorded exemption + its replacement evidence
  blocker: null

state_on_interrupt:
  stage_id: "4_implementation"
  stage_reached: 4
  stage_status: in_progress
  blocker: "<build error | test failure | blocked on advisory clarification>"
  partial_outputs:
    - "product code partial — do not consider shipped"
  # MANDATORY on interrupt: update docs/ai/tasks/{task_id}/handoff.md with current state,
  # files modified so far, last completed task, and next action before stopping.
  # MANDATORY on interrupt: update .project-orchestration/status.json entry with blocker.

resume_entry_point: "read implementation-plan.md for task list (fast: one TDD task, id = task_id); read handoff.md for last completed task; continue from next incomplete task; Gate E.5 still applies to remaining tasks"
```

#### Fix-round limit

Applies in every mode, in Stages 4–6. The same failure gets at most **2 failed
fix rounds**; then the Dev takes over or changes the approach.

- One round = a code fix followed by a real run of the reproduction test that
  still fails for the same symptom. Environment, device, network and build-tool
  failures are not rounds; report them as BLOCKED.
- After each failed round, update `session.json.failed_fix_rounds` under a short
  stable symptom name before trying again. A resumed session continues the count.
  Renaming a symptom does not reset it. Remove the entry once its test passes
  (intermittent: after the run count in `refs/bug-investigation.md` § 6).
- At the limit: stop editing, set `blocker`, and report what was tried, the
  evidence paths and the current hypothesis. Do not start a third round.
- More rounds need the Dev's decision: raise `fix_round_limit` and record it as
  `fix_round_limit_source: "human: <decision and where it was given>"`. In
  `run_mode: auto` the limit is never raised; the Dev takes over instead.

The helpers report `fix_limit_reached` from these declared counts. They cannot
detect a round that was never recorded.

---

## Stage 5 — Verify

When local JUnit capture is opted in, use the discovered command with
`scripts/evidence.py run` and recheck with `verify` before citing the record.
Follow **Optional local JUnit evidence** in `refs/contracts-and-artifacts.md`.
The per-check result never changes the existing Gate F requirements.

Optional `scripts/delivery.py` compares records with plan bindings before
generating a local PR/QC draft. Missing or stale evidence remains visible.
Task advice with `--repo` can hold declared completions for recheck without
editing the session. Existing manual evidence and review obligations still apply.

Optional `scripts/android_verify.py` can execute a discovered connected-test
task on an explicitly selected device through the local evidence runner.
Preflight/server failures remain blockers, never proof that no device exists.
The adapter does not change gates or session state.

Optional UI scenarios (`scripts/ui_scenario.py`) apply only to cases chosen at
planning by `refs/ui-testing.md`. They add evidence and remove no requirement.

```yaml
stage: "5_verify"

input_requires:
  - stage 4 complete (code_owner signals done)
  - context-pack.json: change_type, module_impact_chain
  - Android CLI available

guard_conditions:
  - derive required evidence from Evidence Gate Matrix using change_type
  - derive required regression/security/performance evidence from context-pack regression_test_matrix and quality_gate_plan
  - if Kotlin product code changed: derive kotlin_static_analysis_pass from repo-native checks
  - defect fix: the original reproduction is run again and recorded in evidence/repro-after.txt; not run = NOT_RUN, never PASS (refs/bug-investigation.md § 6)
  - if module_impact_chain present: scope build commands to build_order modules
  - if graph_impact >= medium: run the active architecture-map update (/understand or /graphify . --update)
  - if graph_impact = low: skip architecture-map update (record skip reason in execution.md)

output_produces:
  - .project-orchestration/tasks/{task_id}/evidence/* (all required evidence files; defect fix: the result of the original reproduction in bug-record.md)
  - .project-orchestration/tasks/{task_id}/reports/execution.md (evidence manifest with Gate log and Impact Closure)
  - kotlin_static_analysis_pass evidence or unavailable-tool records when Kotlin product code changed
  - active architecture-map output updated (.understand-anything/ or graphify-out/, if graph_impact >= medium; skip written to skip-log if graph_impact = low)
  - .project-orchestration/tasks/{task_id}/session.json: stage_reached: 5, evidence_collected: [...]
  - .project-orchestration/status.json: entry updated (stage_reached: 5)

state_on_complete:
  stage_id: "5_verify"
  stage_reached: 5
  stage_status: complete
  blocker: null

state_on_interrupt:
  stage_id: "5_verify"
  stage_reached: 5
  stage_status: in_progress
  blocker: "<which required evidence item failed>"
  partial_outputs:
    - ".project-orchestration/tasks/{task_id}/evidence/ (partial)"

resume_entry_point: "re-run only failed evidence commands; already-collected evidence is preserved"
```

---

## Stage 6 — QA Gate

```yaml
stage: "6_qa_gate"

input_requires:
  - stage 5 complete (all required evidence collected)
  - .project-orchestration/tasks/{task_id}/reports/execution.md
  - context-pack.json: change_type, acceptance_criteria

guard_conditions:
  - all required evidence items from Evidence Gate Matrix must be present (Gate F)
  - Kotlin static-analysis evidence must be present or explicitly deferred when Kotlin product code changed
  - every required regression/security/performance row must be passed, blocked, or explicitly deferred
  - no new code changes allowed; QA gate is review only
  - standard / governed: the Independent Reviewer (refs/sub-agents.md § Review worker) runs in a new read-only context with only AC, plan, revisions/diff, evidence summary and the app's review checklist, and gives two verdicts: spec, then engineering; the implementing session never reviews its own change as the independent review

output_produces:
  - .project-orchestration/tasks/{task_id}/reports/execution.md updated with QA review + Gate log
  - Karpathy diff review recorded (fast: spec result and engineering result on separate lines)
  - standard / governed: execution.md § Independent review with the reviewer output and both verdicts, one block per review round, earlier rounds kept; session.json independent_review set (fast: not_required — the Karpathy diff review is the review, as for team tier S)
  - .project-orchestration/tasks/{task_id}/session.json: stage_reached: 6
  - .project-orchestration/status.json: entry updated (stage_reached: 6)

approval_gate:
  - if Karpathy flags CRITICAL or HIGH issues → block and report to human
  - if acceptance criteria not fully covered → block and report to human
  - if required regression/security/performance evidence is missing → block and report to human
  - if a spec finding shows the AC itself is wrong or unclear → ask the Dev; changing it re-opens approval, never adjust the code to a guess
  - if the Independent Reviewer returns CHANGES_REQUIRED on either verdict → back to Stage 4 for the findings, then re-run Stage 5 checks they affect and a fresh review
  - if the Independent Reviewer returns INCOMPLETE and neither says CHANGES_REQUIRED, or it cannot run → record independent_review.status: pending_pr_review and tell the human the PR is not merge-ready until a human reviewer does it

state_on_complete:
  stage_id: "6_qa_gate"
  stage_reached: 6
  stage_status: complete
  blocker: null

state_on_interrupt:
  stage_id: "6_qa_gate"
  stage_reached: 6
  stage_status: in_progress
  blocker: "<unresolved QA issue or missing acceptance coverage>"

resume_entry_point: "QA review findings already written in execution.md; re-check blocking issues only"
```

---

## Stage 7 — Docs / Decision Finalization

```yaml
stage: "7_docs_decision_finalization"

input_requires:
  - stage 6 complete
  - .project-orchestration/tasks/{task_id}/reports/execution.md
  - decision_record path if ADR-lite was required

guard_conditions:
  - no product-code changes allowed
  - if ADR exists: status must become Accepted, Deferred, or Superseded
  - if architecture-doc trigger met (adr_required OR estimated_build_scope in {local-chain, full-project}
    OR change_type: architecture_change OR a confirmed new domain term, which patches § Terms only): section-level patch only, never whole-file rewrite;
    Change Log section always appended; otherwise AUTO-SKIP
  - Task Changelog must summarize behavior changes, not just file diffs
  - Artifact Integrity Check must pass or list blockers
  - fast: the changelog, impact and Kotlin rule closures below are one line each in task-summary.md, not execution.md sections
  - Skill Drift Check must pass or list blockers only when this task modified the orchestrator skill's own files; otherwise AUTO-SKIP must be recorded

output_produces:
  - docs/ai/decisions/ADR-NNNN-<slug>.md updated with final status (GLOBAL, if present)
  - docs/ai/decisions/README.md index row updated to match (GLOBAL)
  - docs/ai/architecture/<domain>.md created-or-updated (GLOBAL, only if trigger condition met)
  - docs/ai/architecture/README.md index updated (GLOBAL, only if trigger condition met)
  - .project-orchestration/tasks/{task_id}/reports/execution.md updated with Task Changelog
  - .project-orchestration/tasks/{task_id}/reports/execution.md updated with Kotlin / Android Rule Closure
  - .project-orchestration/tasks/{task_id}/reports/execution.md updated with Impact Closure
  - .project-orchestration/tasks/{task_id}/reports/execution.md updated with Drift Check: Artifact Integrity Check (always) + Skill Drift Check (only if this task modified the orchestrator skill's own files, else AUTO-SKIP)
  - docs/ai/tasks/{task_id}/task-summary.md written with compact continuity summary; § Prevention lists proposed checks from review findings (refs/sub-agents.md § From finding to check), applied only through their own PR
  - .project-orchestration/tasks/{task_id}/session.json: stage_status: complete
  - docs/ai/tasks/{task_id}/handoff.md: status set to complete; final summary written (fast: only if the file exists)
  - .project-orchestration/status.json: entry updated (stage_reached: 7, stage_status: complete, pr_url if known)
  - .project-orchestration/memory/retro-log.jsonl: one telemetry line from session.json.telemetry (best-effort; refs/contracts-and-artifacts.md § retro-log.jsonl)
  - if TEAM_DOCS_PATH active and coordination mode: current task's locks removed from <TEAM_DOCS_PATH>/active-tasks/<repo>/locks.json and team task archived  [C]

state_on_complete:
  stage_id: "7_docs_decision_finalization"
  stage_reached: 7
  stage_status: complete
  blocker: null

state_on_interrupt:
  stage_id: "7_docs_decision_finalization"
  stage_reached: 7
  stage_status: in_progress
  blocker: "<ADR final status missing | task changelog incomplete | impact closure incomplete | artifact integrity failed | applicable skill drift failed>"

resume_entry_point: "finish execution.md Task Changelog / Impact Closure / Artifact Integrity Check / applicable Skill Drift Check, write task-summary.md, and finalize ADR status"
```

---

## Abandoning a task

Only the Dev abandons a task: the AI work is dropped, restarted from scratch, or
finished by hand. Never infer it from inactivity, a pause, a handoff or a blocker.
At any stage, once the Dev says so:

1. Set `stage_status: blocked` and `blocker: "abandoned: <reason>"` in
   `session.json`, and update the task's `status.json` entry to match.
2. Append one telemetry line with `outcome: "abandoned"`
   (`refs/contracts-and-artifacts.md § retro-log.jsonl`; best-effort).
3. `[coordination mode only]` Remove the task's locks and archive its task file as
   at Stage 7 (`refs/team-docs.md`). If the Dev is finishing it by hand, keep both
   and tell the Dev they now release them.
4. Leave product code as it is. List the uncommitted changes for the Dev to keep or
   discard.

Resume detection skips an abandoned task because it is not `in_progress`. If the Dev
asks for it by task ID, run the integrity reconciliation, take the locks again
(conflict check included), clear `blocker` and set `stage_status: in_progress`. Keep
`started_at` and the telemetry counters.

---

## Session state transitions (summary)

```
Stage -1  complete → stage_id: -1_tooling_preflight          (in preflight.md; copied by Stage 0)
Stage 0   complete → stage_id: 0_intake,  stage_reached: 0,   source_mode, preliminary_ref_tier set
Stage 1   complete → stage_id: 1_discovery, stage_reached: 1, workflow_mode, ref_tier set
Stage 1.5 complete → stage_id: 1.5_clarification, stage_reached: 1.5, clarity_score set
Stage 2   complete → stage_id: 2_requirements, stage_reached: 2, requirements_approved: true
Stage 2.5 complete → stage_id: 2.5_decision_gate, stage_reached: 2.5, adr_status set
Stage 3   complete → stage_id: 3_design, stage_reached: 3, code_owner set
Stage 4   complete → stage_id: 4_implementation, stage_reached: 4
Stage 5   complete → stage_id: 5_verify, stage_reached: 5
Stage 6   complete → stage_id: 6_qa_gate, stage_reached: 6
Stage 7   complete → stage_id: 7_docs_decision_finalization, stage_reached: 7  ← task done

Any interrupt → stage_status: in_progress, blocker: "<reason>" (stage_id stays on the interrupted stage)
```

---

## `session.json` fields

The one schema is `refs/contracts-and-artifacts.md § session.json` (including `stage_id`, `task_brief`, `approval_source`, `preflight`, `ref_tier`). This file only defines which stage writes which fields (the `state_on_complete` / `state_on_interrupt` blocks above).
