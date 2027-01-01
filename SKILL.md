---
name: android-agent-orchestrator
description: Use when starting, planning, analyzing, or implementing any Android task — new feature, bug fix, refactor, migration, AGP upgrade, architecture review, team task tracking, or repo setup. Use when user says start task, new feature, fix bug, analyze repo, migrate, upgrade, implement, review architecture, team task, or set up agents for an Android project.
license: MIT
metadata:
  version: 6.4.0
  category: orchestration
  lanes:
    - orchestrator
    - android-skills
    - android-cli
    - graphify
    - karpathy
  workers:
    - gradle-module-impact-analyzer
  refs:
    - refs/auth-bootstrap.md
    - refs/provisioning-preflight.md
    - refs/clarification-workflow.md
    - refs/sub-agents.md
    - refs/contracts-and-artifacts.md
    - refs/stage-contracts.md
    - refs/compliance-policy.md
    - refs/playbooks.md
    - refs/bug-investigation.md
    - refs/team-docs.md
    - refs/android-cli-compatibility.md
---

# Android Agent Orchestrator v6.4.0

## Activation

Load this skill when the user asks to **start, plan, analyze, or implement an Android task**.

Trigger phrases: `start task` · `new feature` · `fix bug` · `analyze repo` · `migrate` · `upgrade` · `set up agents` · `implement` · `review architecture` · `team task`

**Do not use this skill when:**
- Answering general Android questions without any repo changes planned.
- Explanation-only or documentation read requests with no code output.
- Non-code documentation rewrites unless they accompany a code change.
- Throwaway prototypes where the user explicitly opts out of governance.
- Purely conversational questions about Android APIs or concepts.
- The project is not Android (Kotlin backend, KMP web-only, pure iOS, etc.).
- `TEAM_DOCS_PATH` is set in CLAUDE.md but the path cannot be resolved.

---

## TL;DR

**Audit first. Read the map. Clarify before planning. Approve before coding. One code owner. Evidence closes the task.**

- Stage -1: auth + tooling + optional team `locks.json` conflict check.
- Stages 0–3: intake, discovery, requirements, ADR trigger, executable plan.
- Stage 4: TDD implementation by one owner.
- Stages 5–7: evidence, QA, finalization.
- Stage 8: optional retro; never blocks close.

---

## Workflow Modes

Mode is derived at Stage 0 and finalized at the end of Stage 1. Human override is allowed and must be logged in `session.json`.

| Mode | Use when | Stage sequence | Artifact depth |
|---|---|---|---|
| **fast** | Isolated change with clear AC: UI/resource tweak, single-file bug fix, isolated logic fix, ≤ 2 files, no architecture impact, no escalation trigger | -1 → 0 → 1(inline) → 2(approval only) → 2.5(trigger check) → 3(owner + branch) → 4 → 5 → 6(diff review) → 7(summary) | Follow `workflows/fast.md`. Requirements, context and discovery inline in `session.json`; no requirements/design/plan files; the whole change is one TDD task |
| **standard** | Normal Android feature, multi-file, single module, clear requirements | -1 → 0 → 1 → [1.5] → 2 → [2.5] → 3 → 4 → 5 → 6 → 7 | Requirements ≤ 120 lines, design ≤ 180 lines; the Dev approves the plan once before Stage 4 |
| **governed** | Large feature, migration, multi-module, a § Governed trigger (behaviour change in a sensitive area), any ADR trigger | Full -1 → 7; Tech Lead approves `implementation-plan.md` before Stage 4 | No restrictions |

_`micro` was folded into `fast` (ADR-0001). A legacy session with `workflow_mode: micro` is read as `fast` on resume._

_Stage suffix legend: `(inline)` = content written to `session.json` instead of a separate file. Full definitions: `refs/contracts-and-artifacts.md § Artifact budget`._

**What is never skipped — two layers (ADR-0001):**

- **Safety invariants** — every mode, no exception: no secret in context or output (`refs/auth-bootstrap.md`); one code owner; no PASS without evidence (Evidence Gate Matrix items for the `change_type`); ADR trigger check; Gate E.5 RED/GREEN, replaceable only by a row of `refs/compliance-policy.md § TDD exemption table`; Karpathy diff review; `session.json` state transitions; team-docs lock check when active.
- **Process gates** — required in `standard` / `governed`; `fast` drops them: separate requirements file, Stage 1.5 clarification, design doc, `implementation-plan.md`, full Stage 6 QA report including the Independent Reviewer, Stage 7 artifacts beyond `task-summary.md`, and `handoff.md` unless the code owner changes. Stage 2 approval is never dropped, but in `fast` it may come from Jira (§ FAST approval).

### FAST approval

A `fast` task needs no separate human requirements approval when **all** hold: the Jira issue's acceptance criteria are recorded with source and revision (`approval_source: jira:<KEY>@<updated-timestamp>`), every AC is testable, and no escalation trigger fires. Briefs without Jira (Mode B / C) get a one-line scope confirmation instead (`approval_source: scope_confirmation`). Any scope change after approval re-opens it. `standard` / `governed` always use `approval_source: human`.

### Escalation triggers

A `fast` task escalates to at least `standard` as soon as the task or its diff touches any of these (an ADR trigger still means `governed`):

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

Record the trigger in `session.json.mode_reasons` and in `skip-log.json` as a mode upgrade. Remote Config key values and analytics events alone do not escalate; code that reads or acts on Remote Config does.

### Governed triggers

Touching a sensitive area is enough for `standard`; **changing its behaviour** — not only how it looks — means `governed` (team tier L), even for a few lines:

- purchase, transaction, restore or entitlement handling;
- auth, account, session or keychain logic;
- database schema or migration;
- app startup or SDK initialization order;
- ads SDK or mediation configuration;
- release config, signing, R8 / ProGuard rules;
- manifest permissions, exported components, intent filters;
- a public API or shared-module / BaseLib contract;
- how user data is stored, sent or protected.

Presentation-only changes in these areas — paywall layout or copy, ad slot styling, a settings label — stay `standard` (tier M). When unsure, choose `governed`; a mode is only ever raised during a task, never lowered.

### Team tiers (Mobile AI Delivery Workflow)

The team workflow sizes work as S / M / L / N. AAO maps them so a task never runs at a lighter level than its tier:

| Team tier | AAO mode | Note |
|---|---|---|
| **S** | `fast` when it also fits FAST (≤ 2 files, one module, ≤ 5 AC, no trigger); otherwise `standard` | FAST is stricter than S, so this only ever raises the level |
| **M** | `standard` | The Dev approves `implementation-plan.md` once before Stage 4 — `workflows/standard.md § Plan approval` |
| **L** | `governed` | Tech Lead (or a delegated senior) approves `implementation-plan.md` before Stage 4 — `workflows/standard.md § Plan approval` |
| **N** | out of scope | New app / Sprint 0 is planned by the team; its tasks come back as S / M / L |

### Run mode

`run_mode` says whether a Dev is present. It is separate from `workflow_mode` and changes no gate.

- **`dev`** — default. Everything in this file as written.
- **`auto`** — nobody is in the session. Only when `python3 scripts/auto_run.py mode --repo <app>` prints `auto`; an error means stop, never fall back to `dev`. Never infer it from a ticket, a chat message or a missing reply.

In `auto`, load `docs/autonomous-mode.md` before anything else and follow its § Rules for the agent (ADR-0003 — off by default): only `fast` tasks are implemented, every "stop and ask" becomes a saved question that ends the run, and work is pushed only through `scripts/auto_run.py`.

A Dev may use `save`, `restore` and `take-over` in either mode.

**Override rules (priority order):**
1. Any ADR trigger or § Governed trigger fires → minimum `governed`
2. Any § Escalation trigger fires → minimum `standard`
3. Human explicitly requests a mode → use that mode; log `mode_override` in `session.json` (a human may not request a mode below the floor set by rules 1–2)
4. Task brief is incomplete or ambiguous → minimum `standard`
5. Otherwise → use computed mode from scores

A Jira ticket with a Figma link is not a trigger by itself: a team-tier S UI tweak with a Figma frame can still be `fast`.

Scoring, skip rules, and artifact budgets live in `refs/contracts-and-artifacts.md § Artifact budget` and `refs/compliance-policy.md`.

---

## What to read

**Read long refs by section.** `file § Section` means that section only: print it with `python3 scripts/read_section.py <file> "<Section>"` (several names at once work; no name lists the sections; `--top` leaves out sub-headings). Do not cut it by `#` lines yourself: templates in code blocks contain headings too. Never read `refs/contracts-and-artifacts.md`, `refs/stage-contracts.md`, `refs/compliance-policy.md` or `refs/team-docs.md` whole unless the tier is FULL. Something you already read in this session and still have in context is not read again.

**1. Open one workflow file.** At the start of Stage -1 take a preliminary mode from the brief; when unsure, `standard`.

| Mode | Workflow file |
|---|---|
| `fast` with `graph_impact = low` | `workflows/fast.md` — self-contained; open a ref only where it points to one |
| `standard`, `governed`, `fast` with `graph_impact ≥ medium` | `workflows/standard.md` — stages -1 to 8, approvals, waiting rules, model routing |

**2. Ref tier.** First match wins; the last row catches every remaining combination.

| Tier | Condition | Load on top of the workflow file |
|---|---|---|
| **FULL** | `workflow_mode = governed` · migration · AGP · unfamiliar codebase · god nodes in path | `refs/playbooks.md` + all refs, each before the stage that uses it |
| **LIGHT** | `workflow_mode = fast` AND `graph_impact = low` | nothing |
| **HEAVY** | `source_mode = A` (Jira/Figma/Confluence links present) | `refs/sub-agents.md` |
| **MEDIUM** | everything else — e.g. `standard` with B or C, `fast` with `graph_impact ≥ medium` | `refs/clarification-workflow.md` |

Stage 0 records `preliminary_ref_tier` from `preliminary_mode` + `source_mode`, treating `graph_impact` as `low` (it is not known yet). Stage 1 records the final `ref_tier` from `workflow_mode` + `source_mode` + `graph_impact`. If the final tier or mode is higher, load the added files before the next stage; if it is lower, simply stop loading the optional refs.

**3. In every mode, when it applies:**

| When | Read |
|---|---|
| `.agent-auth.yaml` is missing, or a tool needs a token | `refs/auth-bootstrap.md` |
| A tool is missing, or may be installed or updated | `refs/provisioning-preflight.md` |
| Before an Android CLI or Android Studio command | `refs/android-cli-compatibility.md` |
| `TEAM_DOCS_PATH` is set | `refs/team-docs.md § Always-on rules`; its table names the other sections and when |
| A task that fixes a defect, from Stage 0, every mode | `refs/bug-investigation.md` |
| Resuming an interrupted task | `refs/stage-contracts.md § Resume rule` and `refs/stage-contracts.md § Integrity reconciliation`, before trusting `stage_reached`; take the workflow file from the session's `workflow_mode`, not from the brief; optional read-only review: `scripts/resume.py` (`docs/resume-review.md`) |
| Before any skip, automatic or confirmed | the matching row of `refs/compliance-policy.md § 1`; for a confirmed skip also `refs/compliance-policy.md § 2` |
| A stage would run out of order | `refs/compliance-policy.md § 5`: stop and record the violation |
| Before writing an artifact | the contract header in `refs/contracts-and-artifacts.md § Canonical artifacts` (`--top`), then the artifact's own section there; paths: `refs/contracts-and-artifacts.md § Directory layout` |

---

## Hard rules

1. **Auth first.** `.agent-auth.yaml` is the single source of truth for all tokens. The agent never sees a token: users write tokens into the file themselves (never into chat); the agent never opens the file and never types a token into a command — it uses `templates/agent_auth.py` (`init` / `status` / `exec`). Never log token values. Never commit the file. Default provisioning mode is `audit`.
2. **One code owner at a time** — including sub-agents: only the designated code owner may write files or execute mutations; sub-agents are read-only observers.
3. **One canonical synthesizer.** Orchestrator owns requirements, synthesis, routing, and final go/no-go. No other lane produces canonical artifacts.
4. **No success without evidence.** Never invent commands. Android commands require discovery/cache or documented support; see `refs/android-cli-compatibility.md`.
5. **Stage order is law.** Stages run -1 → 0 → 1 → [1.5] → 2 → 2.5 → 3 → 4 → 5 → 6 → 7 → [8]. Any re-ordering or parallel shortcut not defined in this skill is a violation — stop and report. Stage 8 is bracketed because it is optional and non-blocking (`workflows/standard.md § Stage 8`); the task is already "done" at Stage 7.
6. **Read architecture map before touching code.** When `graphify-out/` exists, read it in Discovery. Understand-Anything → Graphify fallback for new repos.
7. **Karpathy applies to every code-touching step.** Apply principles even without the plugin installed; record how the gate was applied.
8. **Every skip is logged.** Write to `skip-log.json` on every auto-skip and confirm-skip. Before a skip, read the matching row of `refs/compliance-policy.md`. MANDATORY steps cannot be skipped.
9. **ADR ledger is global and immutable.** Never edit Accepted ADR text. When a decision changes, create a new superseding ADR.
10. **`handoff.md` when code owner changes or Stage 4 interrupts** — every mode; `standard` / `governed` also create it at Stage 3. `branch` and `assignee` must be set before Stage 4 begins.
11. **Team docs first, lazy.** If `TEAM_DOCS_PATH` is set, load `refs/team-docs.md § Always-on rules` at Stage -1, before any read or write there; rules 11–14 are defined in full in that section. Reads never change the docs checkout; writes go `begin` → write → `commit-push`.
12. **Task file follows the task `[coordination mode only]`.** Team task file and `planning` locks at Stage 0, `locked` at Stage 3, archived at Stage 7.
13. **Decisions leave a trace `[both modes]`.** A decision affecting other repos → ADR in `<TEAM_DOCS_PATH>/ADRs/` plus a Cross-repo Impacts row.
14. **Warn on session end if docs have unpushed changes.** Never auto-push them unless the stage contract requires it.
15. **Never push the product repo.** The agent never pushes, merges, rebases a shared branch, tags or releases the product repository, under any `commit_policy`; the Dev pushes and opens the PR (Mobile AI Delivery Workflow v0.4). The one push the agent makes is `team_docs_sync.py commit-push` to the **team-docs coordination repo** at `TEAM_DOCS_PATH` — lock and task metadata only, never product code — because a lock other developers cannot see does not prevent a conflict (`refs/team-docs.md § Push scope`). **Only in `run_mode: auto`** (§ Run mode) may the agent also push its own work and state branches, and only through `scripts/auto_run.py`; it still never merges, forces, marks a PR ready or releases.
16. **Task isolation.** Write all task artifacts under `.project-orchestration/tasks/{task_id}/` and `docs/ai/tasks/{task_id}/`. Never read or overwrite another task's directory.

---

> **Audit first. Read the map. Read the task. Clarify before planning. Approve before coding. Parallelize analysis, not authority.** Passing local tests never auto-complete a task or advance its stage.
