# Changelog

## Unreleased

**Planning by behaviour**
- A plan task is one behaviour a test can check, no longer "2–5 minutes of work".
- Plans carry an acceptance map: AC → expected result and its source → test → evidence. Gate E needs a row per AC; Gate F needs a result per AC in `execution.md` § Acceptance results, or NOT_RUN / BLOCKED with an owner. Plans approved earlier are not rewritten.
- Expected values in tests come from the AC, the approved design or an independent example, never from the code's current output. Applies to `fast` too. A refactor that keeps behaviour is proved by the same tests green before and after.
- Ambiguous domain words are looked up in the domain doc's new `## Terms` section and accepted ADRs before asking; confirmed new terms are written back at Stage 7.

**Review in two verdicts**
- The Independent Reviewer answers `spec` and `engineering` separately and both must be clear; `fast` records the same two results in its diff review. A finished review with a single clean `verdict` still counts; `pending_pr_review` can no longer hide a CHANGES_REQUIRED.
- Blocking and major findings become proposals: a test or lint rule when a machine can catch them, otherwise a row in the app's `docs/ai/review-checklist.md` (new template).
- A rule never changes inside the task that suggested it; the checklist, lint, CI and the skill pack change through their own PR.
- `scripts/delivery.py` shows both declared verdicts in the PR draft.

## v6.5.0

**Less to read per task**
- `SKILL.md` keeps what every task needs: modes, triggers, hard rules and what to read. Stages, plan approval, waiting rules, telemetry and model routing moved to the new `workflows/standard.md`; a `fast` task no longer reads them.
- Long refs are read by section, never whole (except ref tier FULL). Every stage names the sections it needs, and `scripts/read_section.py` prints them without being fooled by headings inside code blocks.
- Moved without changing the rules: the `auto` rules to `docs/autonomous-mode.md § Rules for the agent`, team-docs rules 11–14 in full to `refs/team-docs.md § Always-on rules`, the directory layout to `refs/contracts-and-artifacts.md`.
- Removed as duplicates: the minimal operating algorithm, the provisioning mode table and the second ref-load schedule.
- The linter caps the size of `SKILL.md` and checks that every `file § section` pointer names a real section; the broken ones are fixed.

## v6.4.0

- **Bug fixes follow one process in every mode** (`refs/bug-investigation.md`):
  show the symptom before editing product code, record the cause or hypotheses
  that could be proved wrong, and run the original reproduction again after the
  fix. Intermittent bugs record failures / runs. A reproduction that was not run
  again is NOT_RUN. Lint check `bug-investigation` keeps the entry points linked.

## v6.3.0

Aligns AAO with the team Confluence workflow "[Mobile] AI Delivery Workflow" v0.4, where AAO is one Android toolkit (ADR-0002). The separate AAO pilot is dropped; AAO is measured inside the team pilot.

### After the workflow alignment

- **Mode, lock and install rules agree again.** The session schema and FLOW no
  longer raise the mode for Jira + Figma; the linter now also catches
  `Jira+Figma` and "Triggered by" lists. FAST writes team locks at Stage 0
  and confirms them at Stage 3, like the other modes. Install steps no longer
  name a tag that may not exist.
- **`auto_run.py answer` needs `--question <id>`.** A late or repeated reply can
  no longer close another question. `--changes-scope` needs a Jira or PR link,
  as ADR-0003 says.
- **`scripts/checkpoint.py` replaces `git diff` as the `no_commit` rollback
  point**, which left out staged and new files.
- Optional UI scenario tests with mobile-runner: `refs/ui-testing.md` (when to
  use one), test case and scenario templates, and `scripts/ui_scenario.py`,
  which turns a run into a JUnit result for `evidence.py`. Off by default;
  no gate requires it; not tried on a real device.

- **Optional autonomous run mode (ADR-0003; off by default).**
  `run_mode: dev` stays the default and behaves as before. With `run_mode: auto`,
  enabled by both the environment and a policy on the base branch, an agent may
  work on `fast` tasks with no Dev in the session. `scripts/auto_run.py` saves and
  restores task state on a side branch, records questions to humans, lets a Dev
  take over, and pushes the work branch only when its checks pass.
  `scripts/auto_policy.py` repeats the diff rules in the app's CI. Not yet tried on
  a hosted agent or a real app. See `docs/autonomous-mode.md`.
- **FAST rules no longer contradict each other.** The absolute rules, Gate E,
  the Artifact Integrity Check, the resume integrity check and the Stage 3/7
  contracts now exempt `fast` from the plan, handoff and separate closure
  sections that `SKILL.md` and `workflows/fast.md` already drop. The Stage 4
  interrupt handoff still applies in every mode.
- **`scripts/resume.py` reviews `fast` sessions.** `--plan` may be omitted for
  `fast`; expectations come from the optional `session.json.fast_checks`. The
  report shows the recorded approval source. Sessions without the field report
  `fast_checks_not_recorded` and keep manual recovery.
- **Two failed fix rounds, then the Dev decides.** Every mode now stops after 2
  failed fixes of the same symptom, counted in `session.json.failed_fix_rounds`.
  Raising the limit needs a recorded human decision. The helpers report
  `fix_limit_reached`. Task graphs without `retry_limit`, previously unlimited,
  now use this default, and `retry_limit` can only tighten it.
- **`scripts/delivery.py` drafts `fast` handoffs** without `--plan`, from
  `fast_checks` (new optional `ac` label), and lists the holds before handoff.
- **Abandoned tickets count in the pilot report.** Giving up on a task now has
  its own steps (`refs/stage-contracts.md § Abandoning a task`): a telemetry line,
  and released team-docs locks. `scripts/pilot_report.py` adds delivery rate and cost per
  delivered task, abandoned work included, as ADR-0001 states the hypothesis.
  The schema is unchanged. A timestamp without a timezone is now listed as an
  invalid line instead of crashing the report.
- **`standard` records the Dev's plan approval.** `plan_approval` is now required
  before Stage 4 in `standard` (the Dev, once) as well as `governed` (Tech Lead),
  with a Jira comment or PR link, as team workflow v0.4 requires for tier M.
  `scripts/task_graph.py` holds a `standard` graph without it.
- Gate E no longer caps plans at 5 tasks, a leftover of the old FAST plan; the
  Artifact budget (`standard` ≤ 15) is the only limit.
- `scripts/lint-contracts.py` check `mode-consistency` keeps these in step.

- Optional `scripts/android_verify.py` probes explicitly selected adb devices,
  discovers and executes connected instrumented-test tasks through the local
  evidence runner, and captures hashed Android context. Logcat diagnostics
  are opt-in. Fake adb/Gradle regression tests validate orchestration, while
  real emulator testing remains blocked by the current host's adb access.

- Read-only `scripts/resume.py` reviews explicitly selected interrupted sessions,
  current Git context, planned local evidence and supplied stage artifacts.
  Candidate record pointers support interruption after a check completed but
  before progress was saved. Recovery/handoff drafts leave canonical state
  unchanged and never claim full stage integrity.

- Optional plan `verification` bindings and session `check_records` connect
  scoped local JUnit verification to task advice with `--repo`. Declared
  completions with invalid evidence require review and cannot unlock descendants.
- Read-only `scripts/delivery.py` creates a local PR/QC draft with reverified
  results, source revision, planned scope and artifact paths. Standalone
  `evidence.py verify --input` can enforce a planned input scope.

- Optional `aao-task-graph/1` metadata in standard/governed implementation plans,
  with session progress bound to the graph digest. Existing plans remain sequential.
- Read-only `scripts/task_graph.py` advisor, example graph, PR/QC handoff draft,
  validation tests and `docs/task-graph-advisor.md` usage guide.
- Opt-in `scripts/evidence.py run/verify` for local JUnit checks, scoped source
  freshness (including uncommitted and new files), exact test matching, report
  reuse detection and local attempt records. A synthetic CLI example and
  regression tests cover the evidence workflow. Gate and session state remain
  under the existing workflow. Android emulator and trusted CI import are pending.

### Changed

- **The Dev commits** (`refs/contracts-and-artifacts.md § Commit policy`). `commit_policy` defaults to `no_commit`: the agent records a suggested commit message per task and never commits the product repo; `per_task` / `single_commit` only on the Dev's explicit request for that task (`commit_policy_source`), local only. The plan template's "Commit" step is now a policy-aware "Checkpoint"; refactor rollback under `no_commit` is a read-only `git diff` patch.
- **Sensitive behaviour changes are `governed`** (`SKILL.md § Governed triggers`). Changing the behaviour of purchases/entitlement, auth/session, migration, startup/SDK init, ads mediation, release config, manifest permissions/components, shared contracts or user-data handling now means `governed` (team tier L), even for a few lines; presentation-only changes there stay `standard`. `governed` waits for `plan_approval` (Tech Lead or delegated senior, with a Jira comment or PR link) before Stage 4; an AC or scope change re-opens it.
- **Team tiers mapped** (`SKILL.md § Team tiers`): S → `fast` when it also fits FAST, else `standard`; M → `standard`; L → `governed`; N out of scope.
- **Escalation triggers** gain app startup / SDK initialization, shared base library (BaseLib), Remote Config handling logic, deeplinks / push notifications (mirrored in `workflows/fast.md`). Remote Config key values alone still do not escalate.
- **Jira + Figma is no longer a `standard` floor**, so an S UI tweak with a Figma frame can be `fast`. Override rules renumbered; a human may not request a mode below the trigger floor.
- **Independent Reviewer at Stage 6** for `standard` / `governed` (`refs/sub-agents.md § Review worker`, Stage 6 contract, Gate G): a new read-only sub-agent given only AC, plan, revisions/diff and evidence summary; verdict `NO_BLOCKING_FINDINGS | CHANGES_REQUIRED | INCOMPLETE`. If none can run, `independent_review.status: pending_pr_review` and the PR is not merge-ready until a human reviews it. `fast` keeps the Karpathy diff review.
- **Hard rule 15 — never push the product repo.** The documented exception is `team_docs_sync.py commit-push` to the team-docs coordination repo (lock/task metadata only; `refs/team-docs.md § Push scope`).
- `session.json` gains `commit_policy_source`, `plan_approval`, `independent_review`.
- `docs/pilot/README.md` marked as not run separately.

### Added

- `docs/decisions/0002-align-team-delivery-workflow.md`.
- Lint check `delivery-workflow` (`scripts/lint-contracts.py`) with tests: flags a `per_task` default, a Jira + Figma floor, and missing Governed triggers, Team tiers, no-push rule or Independent Reviewer.

### Fixed

- `tests/contracts`: the "CHANGELOG ahead of SKILL" fixture no longer hardcodes the current release.

## v6.2.0

Release of PR8a–PR8c (adaptive workflow, model routing, telemetry). The pilot candidate cohort is this tag; the baseline stays at `7711e6a` (also labelled 6.1.3, so cohorts are told apart by commit, not version).

### Added

- **`scripts/install_skill.py`** — installs the skill pack from `git archive <ref>` into `~/.claude/skills/android-agent-orchestrator` (tracked files only, so `.agent-auth.yaml` and local settings are never copied; `tests/` and `.github/` left out), writes `.aao-install.json` with ref, commit and version, and moves an existing install to `~/.claude/.aao-skill-backups/` (outside `skills/`, so it never loads as a duplicate skill) instead of deleting it. `--check --ref <ref>` exits 1 when the installed commit differs, and reports the installed version even for a hand-copied install. Refuses a symlinked destination. Found because a machine was still running a hand-copied 4.3.0. Documented as QUICKSTART Step 0 and in the pilot run steps; tests in `tests/install/`, run in CI.

### Changed

- **Adaptive workflow: a real FAST path** — AOO-001, AOO-009 (PR8a, `docs/decisions/0001-adaptive-workflow-pr8.md`). FAST used to run every stage and only thin the artifacts ("Micro/fast reduce artifact depth only"), so a one-line fix still needed a requirements approval stop, a one-task `implementation-plan.md`, handoff and the full finalization.
  - **`micro` is folded into `fast`.** One light path; a legacy `workflow_mode: micro` is read as `fast` on resume.
  - **Never-skipped list in two layers** (`SKILL.md`): *safety invariants* in every mode (no secret in context, one code owner, evidence before PASS, ADR trigger check, Gate E.5 per the TDD exemption table, Karpathy diff review, `session.json` writes, team-docs lock check) and *process gates* FAST drops (requirements/discovery/context files — inline instead, Stage 1.5, design doc, `implementation-plan.md` — one TDD task with id = `task_id`, full Stage 6 QA report, separate Stage 7 sections, `handoff.md` unless the owner changes or Stage 4 is interrupted).
  - **FAST approval** (`SKILL.md § FAST approval`, Stage 2 contract): the approval is never dropped but records `approval_source` — `jira:<KEY>@<revision>` when the Jira AC are recorded, testable and no trigger fires; `scope_confirmation` (one line) for Mode B / C; `human` otherwise. A scope change re-opens it.
  - **One escalation list** (`SKILL.md § Escalation triggers`, mirrored in `workflows/fast.md`): billing, auth, security/privacy, DB, public API, release config, manifest permissions/components, multi-module, unclear AC, ads SDK / mediation, paywall / subscription UI. It is an override rule; a human may not force `fast` while a trigger fires.
  - **`workflows/fast.md`** (6.7 KB): the whole FAST path with exact commands; the LIGHT tier now means "this file only", for `fast` with `graph_impact = low` in any source mode, instead of ~186 KB of refs.
  - Compliance matrix, artifact budget, schemas, Stage 2/2.5/3/4 contracts and FLOW updated; `stage-contracts.md § Fast-mode inputs` says which inline field replaces each file input.
- **Model routing without pinned models; Claude Code only** — AOO-011 (PR8b, ADR-0001 decision 5). `SKILL.md` pinned three model IDs and versioned names per stage, routed every `micro` stage (code included) to the smallest model while also stating that one model "is optimal for code", and README advertised Cursor and Codex support that was never tested. Routing now uses two capability tiers: `default` (the developer's session model) for every stage in every mode, including all code writing, and `deep-reasoning` (the most capable model the developer has enabled) only for `governed` Stages 2, 2.5 and 3, switched at a stage boundary and skipped with a note if unavailable. `fast` never steps up; correctness is decided by the evidence gates, not by the model. README now says the pack is written for and tested with Claude Code only.
- **Telemetry and pilot** (PR8c, ADR-0001 decision 7). `SKILL.md` told Stage 8 to append telemetry "using `refs/contracts-and-artifacts.md`", but no such schema existed, and Stage 8 is optional — so nothing could measure whether the FAST path helps.
  - **Schema** `aao-telemetry/1` (`contracts-and-artifacts.md § retro-log.jsonl`): paths and counts only — skill-pack files/sections opened, stops for a human by kind, mode upgrades, timestamps (start, first product-code edit, close), tokens with their source (`host_usage | manual | unavailable`, never estimated), stages per model tier, evidence counts, outcome; `review_iterations` and `escaped_defects` filled in later.
  - **Recording**: running counters in `session.json.telemetry` from Stage 0; Stage 7 appends the line (best-effort, never blocks close); Stage 8 is reflection only. `workflows/fast.md` and the compliance matrix follow.
  - **`scripts/pilot_report.py`**: validates lines (unknown fields rejected so content cannot slip in), measures policy bytes per read at each line's `skill_commit`, and compares `baseline` vs `candidate` per mode against the hypotheses (lead time ≥ 20 % lower, tokens ≥ 15 % lower, FAST policy ≤ 15 KB, escaped defects not higher), reporting `insufficient data` below 5 FAST / 5 STANDARD / 3 GOVERNED samples.
  - **`docs/pilot/README.md`**: what to fill in, how to pick and pair tickets, how to write baseline lines by hand from the transcript (the old skill has no telemetry), how to report, and stop/rollout rules.

### Fixed

- **Second, stale `session.json` schema in `stage-contracts.md`.** It lacked every field added since (`stage_id`, `task_brief`, `approval_source`, `preflight`, `ref_tier`) and still started at `stage_reached: -1`; it is replaced by a pointer to the one schema in `contracts-and-artifacts.md`.
- **Stage 2 / 2.5 / 4 inputs assumed files FAST never writes** (`clarification-brief.md` even when Stage 1.5 was skipped, `requirements/<task>.md`, `context-pack.json`, `implementation-plan.md`); each now names the inline equivalent.

- **Preflight: one implementation for both output formats** (`templates/tooling-preflight.sh`, new `templates/tooling_preflight.py`) — AOO-023. The Markdown (bash) and `--json` (Python) paths were two copies of the same checks and had drifted (only Markdown read `session.json`; Karpathy and architecture-map reporting differed). All checks now run once in a stdlib-only Python core and are rendered as Markdown or JSON. `tooling-preflight.sh` stays the entrypoint (same arguments) and fails with exit 127 and a clear message when `python3` is missing. JSON keeps every existing key and adds `session`; Markdown keeps every section and adds `- Karpathy: <status>` and `- active architecture-map tool: <tool>` summary lines.
- **Preflight: `graphifyy` package always reported missing on hosts without a `python` binary** — AOO-024. Detection now uses `importlib.metadata` in the running `python3` instead of `python -m pip show`.
- **Preflight: commands run without a shell and with a 10 s timeout**; Markdown mode no longer depends on `mktemp`, `head`, `grep`, `find`, `awk`, or `sed`.
- **Preflight: one failing check no longer sinks the whole run.** Each check runs behind an isolation boundary with a renderable fallback; failures are reported as `check_errors` (exception type only — messages can quote file contents) and `check_failed:<name>` non-blocking gaps, in both formats.
- **Preflight: encoding.** A non-UTF-8 `.agent-auth.yaml` is reported as `auth_file: unreadable` (tokens `unknown`, gap `auth_file_unreadable`) instead of crashing; command output is decoded as UTF-8 with replacement; stdout is written as UTF-8 regardless of locale.

- **Preflight: cache reuse required evidence it did not check** — AOO-018. A cache with a valid TTL but a missing/empty `graph_commit`, or in a directory where HEAD could not be read, was reported `fresh`. New `cache.cache_reusable` is `true` only when the TTL is valid AND HEAD is readable AND the directory is a git work tree (the same precondition the full run blocks on — a bare repo has a HEAD but no work tree) AND `graph_commit == HEAD`; `cache_status` names the reason otherwise (`stale`, `graph_stale`, `no_commit`, `head_unavailable`, `not_a_git_work_tree`, `unparseable`, `unknown`). New `--cache-check` flag prints just the cache verdict (git + cache, no tool probes) so the Stage -1 skip decision no longer requires running the full script it is meant to skip. Contracts (`provisioning-preflight.md`, `contracts-and-artifacts.md`, `stage-contracts.md`) now decide on `cache_reusable`.
- **Preflight: session lookup used the retired path** — AOO-019 (script part). The script read `.project-orchestration/memory/session.json`; it now scans `tasks/*/session.json`, lists every task with `stage_reached`/`stage_status`, reports all `in_progress` ids (gap `multiple_in_progress_sessions` when more than one — it never picks), flags unreadable sessions, and reports a legacy `memory/session.json` as a resume candidate (gap `legacy_session_path`). JSON `session` is now `{tasks, in_progress, legacy}`.
- **Preflight: `ready_for_stage_0` was always `true`, and two artifacts claimed the gate** — AOO-022. Nothing ever populated `blocking_gaps`, and `contracts-and-artifacts.md` told consumers to prefer `preflight.json` for boolean gates while the final decision needs task-level rules only the agent can apply. The script now blocks on `not_a_git_work_tree` (Stage -1 `input_requires`) and reports `tooling_ready` instead of `ready_for_stage_0`; the only Stage 0 gate is `ready_for_stage_0` in `preflight.md § Summary`, written by the agent as `tooling_ready` AND `provisioning-preflight.md § Blocking rules`. Markdown output gains a `## Summary` section showing `tooling_ready` and the gaps (and says the final gate is decided in `preflight.md`).

- **Secrets could still reach the agent's context after the paste-in-chat fix** — AOO-021, AOO-002. `auth-bootstrap.md` told the agent to "re-read `.agent-auth.yaml`" and to "use the corresponding token" — i.e. read the file into context and put the token in a command line, both of which land in the transcript. Its MCP table was also wrong: the claude.ai Atlassian connector authenticates with its own OAuth session, not the file's `api_token`. Now the agent never opens the file and never types a token: new `templates/agent_auth.py` is the only reader (`init` creates the file 0600 and never overwrites; `status` reports `set`/`empty`/`missing_key` and permissions, never values; `exec <service> -- cmd` passes credentials as `AAO_*` environment variables and redacts every credential value — and the Basic-auth encoding — from stdout/stderr, refusing to run when a field is empty or `too_short` — 1–3 character values cannot be redacted reliably, so they are reported and never injected, which keeps "every injected value is redacted" true for all inputs). `auth-bootstrap.md` is rewritten around it, with a corrected connector table; SKILL hard rule 1, `provisioning-preflight.md` and the template header follow. The preflight now uses the same parser (no second YAML reader to drift) and reports `auth_file_permissions` with gap `auth_file_permissions_too_open`.
- **Lock index path unified to per-repo** (`SKILL.md` hard rule 11, Stage -1, operating algorithm; `README.md`; `refs/team-docs.md`; `refs/contracts-and-artifacts.md § Team docs locks.json`) — AOO-016. v6.1.3 moved locks to `active-tasks/<repo>/locks.json` but seven references still pointed at the retired global `active-tasks/locks.json`; a reader following those would see "no locks" while writers used the per-repo file. Hard rule 11 also said `[both modes]` although knowledge mode has no locks; it now says coordination mode only.
- **Cross-repo board path** (`SKILL.md` hard rule 13, `refs/team-docs.md`): two references to the removed global `active-tasks/README.md` now point at `active-tasks/shared/README.md`.
- **Legacy lock index**: `refs/team-docs.md` Stage -1 reads now say what to do when the pre-6.1.3 global `locks.json` still exists — report it, treat matching entries as conflicts, ask the human to migrate; never merge it in silently.
- **One readiness gate: `ready_for_stage_0` in `preflight.md`** (`refs/stage-contracts.md § Stage 0` guard, `refs/sub-agents.md`, `refs/provisioning-preflight.md`, `templates/preflight-report.md`, example report) — AOO-020. The Stage 0 guard and the sub-agent contract said `proceed_to_stage_0`. The final gate is now named `ready_for_stage_0` and lives only in `preflight.md § Summary`; the script and the Tooling Preflight Auditor report `tooling_ready`, which the agent combines with the task-level Blocking rules. The report's old "Proceed to Stage 0" decision line is now "Stage 0 constraints" so it is not read as a second readiness flag.
- **Task session path and Stage -1** (`refs/stage-contracts.md`, `refs/provisioning-preflight.md`, `docs/FLOW.md`) — AOO-019 (contract part). `provisioning-preflight.md` told Stage -1 to write `.project-orchestration/memory/session.json`, while every other contract uses `tasks/{task_id}/session.json` — and Stage -1 cannot know `task_id`, which Stage 0 assigns. Stage -1 now writes no task session: its complete/interrupt state and every finding later stages need (`ready_for_stage_0`, blockers, `team_docs.conflict_check`, `team_docs.legacy_lock_index`) go to the new `reports/preflight.md § Stage -1 state` section (`persisted_to` in the contract), and Stage 0 copies them into a `preflight` block of the session it creates. `refs/team-docs.md` Stage -1 reads no longer log into `session.json`. Resume scans are read-only: a resumed task's `stage_reached`, `stage_status`, `blocker` and approvals are not touched by Stage -1. The resume rule scans `tasks/*/session.json`, lists every interrupted task instead of picking one, and reports a legacy `memory/session.json` as a resume candidate. The preflight script's own session lookup is fixed separately (PR2).
- **Version headers** (`SKILL.md` heading, `README.md`, `docs/FLOW.md`) now match the 6.1.3 frontmatter — AOO-004.
- **Resume could not tell Discovery from Clarification** — AOO-008. Stage 1 and Stage 1.5 wrote identical state (`stage_reached: 1`) but have different resume points. `refs/stage-contracts.md` now has a § Stage order table (1.5 and 2.5 are steps of their own) and every `state_on_complete` / `state_on_interrupt` writes a canonical `stage_id` (the contract's `stage:` value) plus a matching `stage_reached` — Clarification is now `1.5`. Integrity reconciliation walks that order. `session.json` and `status.json` schemas gain `stage_id`.
- **Integrity reconciliation wrote during the resume scan.** Its rollback step changed `session.json` and `skip-log.json` before the human picked a task, contradicting the read-only scan rule. Reconciliation is now read-only until the human chooses to resume that task; tasks not picked are untouched.
- **Legacy sessions** without `stage_id` are migrated on resume only: from `stage_reached`, with `1` disambiguated by `clarification-brief.md` (→ `1.5_clarification`), a Clarification skip in `skip-log.json` (→ `1_discovery` complete — a skipped stage never becomes `stage_id`), or `stage_status`; if still ambiguous the human chooses between the two resume points. § Stage order defines **Next stage**: resume `stage_id` when `in_progress`, else the first later stage not recorded as skipped (e.g. Discovery complete + Clarification skipped → Requirements).
- **Mode C was both "block" and "user message only"** — AOO-014. `SKILL.md` and `clarification-workflow.md` said Mode C blocks, `stage-contracts.md` and `FLOW.md` treated the message as the source, and the LIGHT tier required Mode C. Mode C is now "no links and no local docs — the message is the brief" with its own worker list; Stage 0 records the message as `session.json task_brief` with `brief_usable`, and Stage 1's input contract names it as the Mode C source (it previously still required links or `docs/ai/inputs/`); any mode blocks only when the brief yields no goal or no testable acceptance criterion, and then asks for exactly the missing parts.
- **Ref tier chosen before its inputs existed** — AOO-015. Stage 0 "determined" the tier although `workflow_mode` and `graph_impact` are final only after Stage 1, and the tier table left combinations such as fast + docs-only unmatched. Stage 0 now records `preliminary_ref_tier` (graph impact assumed low), Stage 1 records the final `ref_tier` and loads any added refs; the table is first-match-wins with MEDIUM as the catch-all.
- **Stage -1 team-docs reads mutated the docs checkout** — AOO-013. `refs/team-docs.md § Reads` started with `git pull --rebase`, in both modes, so a read-only preflight could fail on a dirty tree or leave a half-finished rebase. Reads now `git fetch` and read each file with `git show <upstream>:<path>` (upstream resolved from the checked-out branch, never assumed); no upstream → read the checkout and record `team_docs.sync: no_upstream`; fetch failure → read locally, warn for `[both]` reads, and record `conflict_check: unknown` so Stage 0 does not write locks without the human's go-ahead; unpushed local commits are reported. `pull --rebase` happens only in § Writes, which now requires a clean checkout, aborts and asks on rebase conflicts (never auto-resolving `locks.json`), and retries a rejected push once. SKILL hard rule 11 and the Stage -1 contract follow.
- **Team-docs writes could never push, and `no_upstream` looked fresh** (review of the read-phase fix). The write steps said: pull → write the task's files → push, with "checkout must be clean before every pull/push" — but the task's own new files make it dirty, and nothing committed them. `no_upstream` also read the local checkout without marking lock data unverified. New `templates/team_docs_sync.py` makes the protocol executable: `read` (fetch + `git show <upstream>:<path>`, never touches worktree/index/HEAD; `no_upstream` and `fetch_failed` both give `lock_freshness: unknown`), `begin` (refuses a checkout that was already dirty — those changes are not the task's — then `pull --rebase`), and `commit-push -- <paths>` (fails if any other path changed, stages exactly those paths, commits, checks clean, pushes with one rebase+retry; rebase conflicts are aborted and reported, never auto-resolved). Every write step in `refs/team-docs.md` (Stage 0, 2.5, 3, 7 and stale-lock reclaim) now uses it with its explicit path list; SKILL hard rule 11 and the Stage -1 contract follow. `tests/team_docs/` (11 tests) runs it against real git: a bare remote plus two clones, a dirty/diverged reader, missing upstream, an unreachable remote, unrelated changes, a rejected push and a rebase conflict.
- **Three conflicting TDD exemption rules** — AOO-007, AOO-017. README said the RED/GREEN loop had "no exceptions"; the compliance matrix marked RED and GREEN "never skippable"; `contracts-and-artifacts.md § Gate E.5` said exemptions were "CONFIRM-SKIP only"; while `compliance-policy.md` listed five categories, one of them AUTO-SKIP. There is now one `§ TDD exemption table` in `compliance-policy.md` with, per row, the `reason`, binding tier, a scope rule checked against the actual diff, the replacement evidence that must be recorded, and what is still required. Everything else (README, SKILL Stage 4 and Gate E.5, the matrix, the Gate E.5 contract, Stage 4 contract, FLOW, playbooks) points to it. New rows: `resource-presentation` (AUTO-SKIP: colours, dimens, styles, text-only string edits, drawables, fonts — no renames, no placeholder changes, no layout/navigation/`res/xml`/manifest/code) and `manifest-config` (CONFIRM-SKIP: build changes that also touch the manifest). Navigation, `res/xml`, menus, binding expressions and listener attributes are explicitly never exempt. The skip-log record gains `scope_check` and `confirmed_by: policy | human`.

### Added

- **`tests/preflight/test_preflight.py`** — AOO-003 (first slice). Fixture-based black-box tests with PATH stubs for `android`, `adb`, `git`, `python3`: token detection regressions from AOO-012a (empty template, GitHub-only, inline comment, commented-out keys, values never printed), Android command discovery, `graphifyy` detection without `python`, cache status, JSON/Markdown parity (tokens, command support, missing and unreadable states), secrets absent from stdout and stderr, non-UTF-8 inputs, check isolation, and missing `python3`. Set `AAO_PREFLIGHT_SCRIPT` to run the suite against another copy of the script.
- **`tests/pilot/test_pilot_report.py`** (19 tests): validation (missing/unknown fields, enums, timestamps, paths outside the pack), policy bytes for files and sections at a recorded git commit, medians and verdicts per cohort and mode, insufficient-sample and unavailable-token handling, invalid-line reporting, both CLI formats, and consistency with the contract schema and the pilot README example.
- **`tests/auth/test_agent_auth.py`** (26 tests): parser on the real template and nested `projects[]`, quotes and comments, per-field project overrides, `init` permissions and no-overwrite, `status` never printing values (tokens, domain, email), permission detection/fix, `exec` env injection, stdout/stderr and Basic-auth redaction, exit-code passthrough, refusal on empty and 1–3 character tokens, an every-injected-value-is-redacted check, and no traceback or secret on unreadable files.
- **CI** (`.github/workflows/preflight-tests.yml`) runs both suites on Ubuntu and macOS.
- **`scripts/lint-contracts.py`** + CI (`.github/workflows/contracts-lint.yml`): fails on the retired lock/board/session paths, state blocks without the right `stage_id`/`stage_reached`, a skipped stage mapped to `stage_id` or no **Next stage** rule, a Stage 1 input contract without the Mode C `task_brief`, a sub-agent emitting the final gate or a claim that the script shares its field name, a § Stage order table that does not list every stage, a final ref tier at Stage 0, pull/rebase/merge/checkout/reset/stash in the Stage -1 team-docs reads, raw `git push` / `git pull --rebase` / `git add .` in team-docs instead of the sync helper, a `no_upstream` read not marked `unknown`, a `micro` mode outside legacy notes, a never-skipped list without its two layers, an escalation list that differs between `SKILL.md` and `workflows/fast.md` or lacks the Vulcanlabs triggers, a Stage 2 without `approval_source`, a `workflows/fast.md` over 12 KB or pointing at missing files, a second `session.json` schema, a pinned model ID or versioned model name, a Cursor/Codex support claim, a routing table that steps up outside `governed`, TDD exemption drift ("no exceptions", "CONFIRM-SKIP only", a second table, unknown tiers, skip-log reasons that differ from the table rows), `proceed_to_stage_0`, any Stage -1 section (contract or team-docs reads) that writes a task `session.json`, Stage -1 states without `persisted_to: reports/preflight.md`, and any version header that differs from `SKILL.md` frontmatter. Lines containing "legacy" (migration guidance) are allowed; CHANGELOG and review docs are not scanned. `tests/contracts/test_lint_contracts.py` (59 tests) injects each regression into a copy of the pack and checks it is caught, and checks that legacy notes, CHANGELOG history and an `Unreleased` section are not flagged.

## v6.1.3

### Changed

- **Zone structure for `active-tasks/`** (`refs/team-docs.md`, `refs/stage-contracts.md`, `SKILL.md`, `vulcan-android-docs/CLAUDE.md`): replaced flat global board with two-zone layout:
  - `active-tasks/shared/README.md` — Cross-repo Impacts visible to ALL repos (lib writes here)
  - `active-tasks/<repo>/` — coordination zone per-repo (board + locks); only coordination-mode repos have a directory here
  - Knowledge-mode repos (single-dev apps, library-vulcan) have NO directory in `active-tasks/`
- **`locks.json` moved per-repo** (`active-tasks/<repo>/locks.json`): eliminates cross-repo lock noise; chatsmith only reads its own locks; iptv/psp are invisible to chatsmith and vice versa
- **`active-tasks/README.md` (global board) removed**: replaced by `shared/README.md` (Cross-repo Impacts only) + per-repo `README.md` (per coordination zone). Token cost reduced — Stage -1 no longer loads a board with 50+ repos.

### Migrated in vulcan-android-docs

- Created `active-tasks/shared/README.md`
- Created `active-tasks/chatsmith/README.md`
- Removed `active-tasks/README.md`, `active-tasks/android-actioncam/`, `active-tasks/library-vulcan/`
- Updated `active-tasks/REPO_BOARD_TEMPLATE.md` for coordination zone format

## v6.1.2

### Added

- **`TEAM_DOCS_MODE: coordination | knowledge`** (`refs/team-docs.md`, `refs/stage-contracts.md`, `SKILL.md`): new per-repo flag controlling which team-docs operations run.
  - `coordination` (default): full protocol — locks + boards + task files + ADRs + standards + archive. Designed for multi-dev repos (e.g. chatsmith).
  - `knowledge`: lite protocol — ADRs + standards only; no task files, no locks, no boards, no archive. Cross-repo decisions (ADR creation + `Cross-repo Impacts` row) still run in both modes. Designed for single-dev repos and library-vulcan.
- **`[C]` / `[both]` mode markers** added to all `## Reads` and `## Writes` steps in `refs/team-docs.md` and to all `if TEAM_DOCS_PATH active` lines in `refs/stage-contracts.md` (Stage -1, 0, 3, 7).
- **Hard rules 11, 12, 13** updated in `SKILL.md` to reference `TEAM_DOCS_MODE` and note which operations are mode-conditional.

## v6.1.1

### Fixed

- **Canonical design doc schema without Spec Kit dependency** (`refs/contracts-and-artifacts.md`, `refs/stage-contracts.md`, `refs/compliance-policy.md`, `SKILL.md`): defined `docs/ai/tasks/{task_id}/design/design-doc.md` with stable required sections and trigger-based applicability.
- **Reduced Stage 3 design ceremony**: design doc is mandatory only when `workflow_mode=governed`, `graph_impact≥medium`, or ADR-lite was triggered; micro/fast and low-impact standard tasks auto-skip it while still requiring `implementation-plan.md`.

## v6.1.0

### Changed

- **`SKILL.md` trimmed to pointer-only stage guidance**: moved detailed stage procedures out of the entrypoint and kept conductor rules, mode routing, hard rules, stage pointers, directory shape, and ref-load schedule. This reduces per-task context load while preserving mandatory gates through refs.
- **Team docs conflict check now uses `active-tasks/locks.json`** (`SKILL.md`, `refs/team-docs.md`, `refs/stage-contracts.md`, `refs/contracts-and-artifacts.md`): Stage -1 reads the lightweight lock index first and opens markdown boards/task files only on conflict, write, or explicit team-status work.

### Added

- **Android CLI compatibility contract** (`refs/android-cli-compatibility.md`, `refs/provisioning-preflight.md`, `refs/contracts-and-artifacts.md`, `templates/tooling-preflight.sh`): Stage -1 discovers optional Android/Android Studio commands, caches support in `tooling-cache.json`, and requires later stages to use cached/documented command support or the fallback matrix before calling Android CLI commands.

## v6.0.1

### Fixed

- **Stage 7 wording synchronized** (`SKILL.md`, `docs/FLOW.md`, `refs/stage-contracts.md`, `refs/contracts-and-artifacts.md`, `refs/compliance-policy.md`, `refs/playbooks.md`): Artifact Integrity Check is always mandatory; Skill Drift Check runs only when the task modified orchestrator skill files (`SKILL.md`, `refs/**`, `templates/**`, `docs/FLOW.md`, or `CHANGELOG.md`), otherwise it is AUTO-SKIP.
- **Commit policy wording synchronized** (`SKILL.md`): Stage 3 implementation-plan tasks now require a `commit_policy`-aware commit/checkpoint instruction instead of always requiring a commit message; Stage 4 follows `per_task`, `single_commit`, or `no_commit`.
- **Version drift fixed** (`SKILL.md`, `README.md`, `refs/*.md`, `docs/FLOW.md`): bumped skill docs to `6.0.1`, added an explicit README current-version line, and removed the stale `v4.18.0` flow header.

## v6.0.0

### Breaking changes

- **New `micro` workflow tier** below `fast`. For single-file, purely-additive, no-shared-state changes (new constant, new isolated pure function, new log line). `session.json`/`context-pack.json` `workflow_mode`/`preliminary_mode`/`mode_override` enums now include `micro` everywhere they appear. `implementation-plan.md` is still MANDATORY in micro mode (collapses to 1 task entry) — never skipped, since Gate E.5 RED evidence depends on it. Auto-upgrades to `fast` if scope turns out to be more than 1 file, modifies existing behavior, or needs >1 plan task.
- **`graph-stamp.json` relocated** from `.project-orchestration/tasks/{task_id}/memory/` to `.project-orchestration/memory/` (GLOBAL). It was a repo-level artifact (one graph per repo, keyed to `git rev-parse HEAD`) incorrectly scoped per-task — every task was tracking its own redundant copy of the same fact. Read by every task at Stage -1; written by whichever task/stage rebuilds or updates the graph.
- **Ref-load tier table fixed** (`SKILL.md` § When to load refs): the LIGHT/MEDIUM/HEAVY/FULL condition column previously reused "Mode A/B/C" — the same letters as `source_mode` — as if it meant task complexity. A governed migration with no Jira link could resolve to LIGHT tier. Table now keys explicitly off `workflow_mode`/`source_mode`/`graph_impact`, with an explicit "highest matching tier wins" precedence rule.

### Added

- **Resume integrity reconciliation** (`refs/stage-contracts.md`, new compliance-policy.md § 3 rule #20): before offering to resume an interrupted task, verify the declared `stage_reached`'s MANDATORY output artifacts actually exist on disk — walk backward to the highest stage where everything checks out, and roll `stage_reached` back if the session file was lying (crash between writes, manual deletion, failed git op). Previously `session.json` was trusted blindly.
- **Stale-lock TTL + reclaim policy + tiebreak** (`refs/team-docs.md` § Stale lock reclaim policy, mirrored in `vulcan-android-docs/CLAUDE.md`): locks older than 7 days (tunable) can be reclaimed via CONFIRM-SKIP instead of blocking forever on an abandoned task. Added earliest-`Since`-wins tiebreak plus a mandatory post-push re-verify step that actually closes the residual race window the v5.0.0 anti-race protocol only detected on the *next* stage transition.
- **`build-only` TDD exemption category** (`refs/compliance-policy.md` § TDD exemption categories): fixes a real contradiction where Stage 4's "no exceptions" iron law required a failing test before any product code, while the Evidence Gate Matrix only ever required `build_success` for `dependency_change`/`config_change` — impossible to satisfy literally (no test can fail for an AGP version bump). Auto-qualifies (no ask) when the diff touches only build/config files.
- **Stage 8 — Retro (optional, non-blocking)** (`SKILL.md`): best-effort append to a new global `retro-log.jsonl` — cycle time, mode-changed-mid-task flag, gates that failed on first try, skip count. Never gates close. Intended to feed `continuous-learning`/`continuous-learning-v2` to refine scoring thresholds over time.
- **Ref-load schedule, consolidated** (`SKILL.md`, new § near the end): one table listing every stage → ref-to-load pairing that was previously scattered across ~14 inline `→ Load refs/...` pointers through the file.
- **Headless UI-evidence degradation tier** (`refs/contracts-and-artifacts.md` § Degraded evidence: no device/emulator attached): `ui_change` evidence in a device-less environment (CI, sandboxed host) now has a defined substitution path (Compose semantics → Robolectric/paparazzi → uncollectable-with-follow-up) instead of forcing a CONFIRM-SKIP ask on every headless UI task or silently passing with no record.

### Changed

- `SKILL.md`: version 5.0.0 → 6.0.0; all `refs/*.md` version headers bumped to match.
- Artifact budget (`refs/contracts-and-artifacts.md`): added `micro` row; requirements ≤15 lines inline, discovery note + design doc AUTO-SKIP, exactly 1 implementation-plan task, Evidence Gate Matrix explicitly marked `unrestricted` (never lightened by mode).

---

---

## v5.0.0

### Breaking changes

- **Hard rules: 24 → 13.** Rules 1 (Run Stage -1), 2 (Default to audit), 3 (Do not install), 6 (Sub-agents read-only), 7 (Do not skip Clarification), 11 (No invented commands), 13 (If sources disagree), 15 (Serena read-only), 16 (Compliance first), 18 (Task isolation), 21 (status.json always current) removed or merged. Sub-agents read-only clause merged into Rule 2 (one code owner). No-invented-commands clause merged into Rule 4 (no success without evidence). Task isolation moved to Directory layout section.
- **`TEAM_DOCS_PATH` variable support.** When defined in project CLAUDE.md, enables cross-team file-lock coordination via a shared docs repo. Skill hard-stops on file conflicts at Stage -1. New hard rules 11–13 govern team task lifecycle.
- **Stage -1 extended.** Team Docs Check now runs as the first step when `TEAM_DOCS_PATH` is set: reads global + per-repo boards, matches planned scope against locked files.
- **Stage 0 extended.** Team Task Create: copies task template, writes pending lock entries (`⏳ planning`) immediately — race condition prevention.
- **Stage 2.5 extended.** ADR cross-link to team task file; "affects other repos" heuristic defined (shared modules, published APIs, root build config).
- **Stage 3 extended.** Pending locks upgraded to `🔒 locked` with final file list from `implementation-plan.md`.
- **Stage 7 extended.** Team Task Archive: move task file to `archive/YYYY-MM/`, remove lock entries.
- **New ref: `refs/team-docs.md`.** Contains team docs protocol, file format spec, fallback template, anti-race rules, and `git pull --rebase` requirements before every write.
- **Stage 1.5 trigger checklist reduced from 6 → 4 conditions.** "Two or more sources contradict" and "Graph shows god nodes" removed (former covered by Ambiguity Detector, latter is edge case now in refs).
- **Serena activation matrix moved to `refs/sub-agents.md`.** No longer duplicated in SKILL.md.
- **`SKILL.md` version history sections removed.** All version history lives in `CHANGELOG.md` only.

### Added

- `refs/team-docs.md`: team docs integration protocol with file format spec, fallback template, anti-race note, and `git pull --rebase` guards on all write operations.
- "team task" added to trigger phrases in description and Activation section.
- `TEAM_DOCS_PATH` not-resolvable case added to "Do not use this skill when".
- Directory layout section now shows `<TEAM_DOCS_PATH>/` tree.
- Note on team docs vs per-repo artifacts (team docs is shared coordination layer only).

### Changed

- `SKILL.md`: version 4.10.1 → 5.0.0; TL;DR trimmed to 4 bullets; Workflow Modes section compacted; Hard rules rewritten (24 → 13); Serena matrix pointer only (detail in refs/sub-agents.md); Tool action rules trimmed (detail in refs/provisioning-preflight.md); Minimal operating algorithm 15 → 10 steps.

---

---

## v4.18.0

### Added

- **Fast/standard code-snippet relaxation** (`refs/contracts-and-artifacts.md`, `refs/compliance-policy.md`): `implementation-plan.md`'s RED/GREEN code bodies are optional outside `governed` mode; exact file path, test method name, command, and expected output remain mandatory in every mode.
- **Drift Check split** (`refs/contracts-and-artifacts.md`, `refs/compliance-policy.md`, `SKILL.md`, `refs/stage-contracts.md`): Artifact Integrity Check (always MANDATORY) separated from Skill Drift Check (MANDATORY only when the task modified the orchestrator skill's own files, else AUTO-SKIP) — fixes product-repo tasks being forced through skill-repo-only version-sync checks.
- **Evidence Gate Matrix absent-tool handling** (`refs/contracts-and-artifacts.md`, `refs/compliance-policy.md`): the Kotlin-static-analysis-only "record unavailable, don't block" pattern now applies to every required evidence item, gated on a literal detection-command output, not just an assertion.
- **Unavailable-tool record** (`refs/contracts-and-artifacts.md`): shared JSON shape (tool, detection_command, detection_output, status, recorded_at) defined once, referenced by name everywhere a tool may be missing.
- **Lightweight task-type scoring signals** (`SKILL.md`, `refs/playbooks.md`): new low-signal complexity/risk rows for UI copy/pixel tweaks and dependency patch/minor bumps, cross-referenced to existing TDD-exemption and `dependency_change` mechanisms.
- **`commit_policy`** (`refs/contracts-and-artifacts.md`, `SKILL.md`): `per_task | single_commit | no_commit`, default `per_task`, human-request-only; `no_commit` requires a non-git refactor checkpoint.
- **Autonomy policy** (`refs/compliance-policy.md`): documents the existing AUTO-SKIP/CONFIRM-SKIP boundary for discoverability — no tier changed.

## v4.17.0

### Added

- **Kotlin/Android official-rule enforcement** (`SKILL.md`, `refs/contracts-and-artifacts.md`, `refs/compliance-policy.md`, `refs/stage-contracts.md`, `refs/sub-agents.md`): Kotlin product-code changes now require `kotlin_android_rule_checklist`, `kotlin_static_analysis_pass`, and Kotlin / Android Rule Closure evidence.
- **Static-analysis overlay** (`refs/contracts-and-artifacts.md`): Stage 5 must run repo-native Android/Kotlin checks when configured: Android lint, module lint, `ktlintCheck`, `detekt`, `spotlessCheck`, formatter/check tasks. Configured tool failures block Gate F; missing tools are recorded as `unavailable`.
- **Official-reference review tier** (`SKILL.md`, `refs/contracts-and-artifacts.md`): Kotlin convention review now records `agent | official_docs | skill_docs | general_knowledge | not_applicable`, and `general_knowledge` is degraded evidence only when official docs/companion skills are unavailable.
- **Kotlin LSP wording update** (`SKILL.md`, `refs/sub-agents.md`, `refs/provisioning-preflight.md`, `refs/playbooks.md`): Kotlin Language Server is treated as JetBrains official Alpha with experimental AGP support; diagnostics run only when project support is confirmed or the developer opts in.

## v4.16.0

### Added

- **Impact + regression planning layer** (`SKILL.md`, `refs/contracts-and-artifacts.md`, `refs/stage-contracts.md`, `refs/sub-agents.md`, `refs/compliance-policy.md`): `context-pack.json` now records `impact_assessment`, `regression_test_matrix`, `quality_gate_plan`, and `follow_up_watchlist` for code-touching tasks. This makes the agent explicitly answer: which features are affected, which features must be retested, which security/performance/accessibility checks apply, and which limitations are deferred.
- **Impact Closure** (`refs/contracts-and-artifacts.md`, `refs/stage-contracts.md`, `refs/compliance-policy.md`): `execution.md` must close every required regression/security/performance row with evidence, blocker, or deferred follow-up before Gate G can pass.
- **`task-summary.md` continuity artifact** (`refs/contracts-and-artifacts.md`, `SKILL.md`, `README.md`, `QUICKSTART.md`): Stage 7 writes a compact completed-task summary so future overlapping tasks can load a cheap memory artifact before reading full requirements/design/execution history.
- **Compliance hardening** (`refs/compliance-policy.md`): new mandatory rows for impact/regression planning, required regression/security/performance evidence, Impact Closure, and task-summary generation. New hard rule #28 prevents code-touching tasks from closing without explicit impact and quality outcomes.
- **"Code-touching task" definition** (`SKILL.md` § Stage 1, `refs/contracts-and-artifacts.md`): precisely defined as task types [E]-[J] per `docs/FLOW.md` / any task where `change_type` gets set, as opposed to [A]-[D] (Analyze, Bootstrap, Update, Refresh-graph) which end after Stage -1 — replaces the earlier ambiguous "analysis-only or tooling-only" phrasing with a term cross-referenced to the existing task-type taxonomy.
- **Fast-mode lite scope for the impact/regression layer** (`SKILL.md` Fast Mode table + hard rule #28, `refs/contracts-and-artifacts.md` `artifact_budget.fast`): Impact + Regression Plan, Impact Closure, and `task-summary.md` stay MANDATORY for code-touching tasks but scope to the directly changed feature + signal-triggered `quality_gate_plan` categories only in fast mode — matching every other fast-mode artifact reduction already in this skill. A fast-mode task whose regression/impact data reveals indirect impact auto-upgrades to `standard` (same shape as the existing >5-ACs rule).

### Changed

- Stage 2 requirements now include an Impact / Regression section.
- Stage 3 implementation plans now include per-task regression/security/performance checks and evidence paths.
- Stage 6 QA now verifies regression matrix coverage and security/performance outcomes in addition to acceptance coverage and Karpathy review.

## v4.15.0

### Added

- **Kotlin/Android convention verification** (`refs/sub-agents.md`, `refs/contracts-and-artifacts.md`, `SKILL.md`, `refs/compliance-policy.md`, `refs/provisioning-preflight.md`, `docs/FLOW.md`): the only prior checks (Karpathy: "surgical, no over-engineering") were generic — zero reference anywhere to Kotlin coding conventions, Jetpack/Compose best practices, or clean architecture. Stage 3 now computes `kotlin_convention_scope[]` **once** from the requirements' Affected Areas + `change_type` (mapping table in `refs/contracts-and-artifacts.md` § Kotlin/Android convention scope: Compose UI → `compose-multiplatform-patterns`, ViewModel/Repository/Navigation/DI → `android-clean-architecture`, coroutines/Flow → `kotlin-coroutines-flows`, tests → `kotlin-testing`, any Kotlin file → `kotlin-patterns`), written into `implementation-plan.md`'s header — Stage 4 reuses it, never recomputes. Android Advisor consults the matching companion skill(s) as design-time reference (`convention_refs_consulted[]`).
- **Stage 4 step 11's existing Karpathy dispatch widens** to also run the convention check when `kotlin_convention_scope` is non-empty — no new mandatory reviewer step. Three-tier fallback: `kotlin-reviewer` agent (active diff inspection) → companion skill docs (reference) → general Kotlin/Android knowledge — mirrors Karpathy's own existing degrade-gracefully pattern. **The check may degrade through these tiers, but recording which tier was used (`kotlin_convention_check: agent | skill_docs | general_knowledge | not_applicable`) in `execution.md` is never optional** — new hard rule #27, new item in compliance-policy.md §3 "What can never be bypassed", new Drift Check item.
- `refs/compliance-policy.md`: new row "Stage 3 Android Advisor convention consult" (AUTO-SKIP when scope empty). Existing "Stage 4 quality review (Karpathy) per task" row's *description* widens to "Karpathy + Kotlin/Android convention" — its **tier stays MANDATORY — never skippable, unchanged**, so historical `skip-log.json` entries keep their meaning under the append-only audit rule.
- `refs/contracts-and-artifacts.md`: Decision Ownership table gains a "Kotlin/Android idiom & convention compliance" row. **Deliberate non-change:** no new `preflight.json` field — same reasoning as Figma MCP tool detection, a bash script cannot introspect which agents/skills the AI itself has loaded.
- Lane E ("Karpathy guidelines") description extended to mention Kotlin/Android convention verification. Lane B ("Android skills" — the external `android` CLI tool) is unchanged; it is a distinct concept from the Claude Code companion skills this feature uses.

## v4.14.0

### Added

- **Figma MCP-first, PAT fallback** (`refs/clarification-workflow.md`, `refs/auth-bootstrap.md`, `SKILL.md`): Figma Reader now self-checks the agent's own tool list at Stage 1 activation for Figma Dev Mode MCP tools (`get_metadata`, `get_design_context`, `get_variable_defs`, `get_screenshot`, `get_code_connect_suggestions`, `search_design_system`, `download_assets`) — no token needed on this path, auth handled by the MCP server via the developer's logged-in Figma desktop app. `figma.personal_access_token` + REST API is now explicitly the fallback, used only when MCP tools are absent. Ordered tool-call procedure added: `get_metadata` first (never call `get_design_context` unscoped on a whole-file link), then scoped `get_design_context`, `get_variable_defs` once per file, `get_screenshot` on the top-level frame. New hard rule #26: MCP availability is self-checked by the agent, never assumed from Stage -1 preflight (a bash script cannot detect MCP tool presence) — **deliberate non-change:** no new field added to `preflight.json` for this.
- **Figma Reader extended output** (`refs/sub-agents.md`): gains `design_tokens[]` (raw colors/spacing/typography from `get_variable_defs`), `component_reuse[]` (from `get_code_connect_suggestions`/`search_design_system`), `assets_exported[]`, `screenshot_ref`, `node_id`, `candidate_frames[]`, `access_mode: mcp|rest_api`. These are raw Figma-side findings only — Figma Reader never checks the target codebase for existing resources.
- **Scope disambiguation before extraction** (`refs/clarification-workflow.md`, `refs/sub-agents.md`): a Figma page/section/frame can contain multiple distinct layouts (different screens, or multiple states/variants of one screen). Figma Reader must inspect `get_metadata`'s node tree before calling `get_design_context`/`get_variable_defs`/`get_screenshot` — if more than one plausible screen-level frame is found, match against the task description first; if ambiguous, stop and ask the developer which frame(s) are in scope rather than guessing or processing all of them. Unselected frames are recorded in `candidate_frames[]` for transparency.
- **Android Advisor gains `token_reuse_recommendation[]`** (`refs/sub-agents.md`): resolves Figma Reader's raw `design_tokens[]` against existing `colors.xml`/`dimens.xml`/`Theme.kt` when Android Advisor has codebase read access (Stage 1.5 or Stage 3 memo). Same "reader observes, advisor recommends" split already used by Graph Impact Reader vs. Android Advisor's existing `recommended_api_or_pattern`.
- **Figma reference screenshot formalized as a Stage 1 Discovery artifact** (`refs/contracts-and-artifacts.md`): `get_screenshot` output saves to `docs/ai/tasks/{task_id}/discovery/figma/<screen>.png` — explicitly a distinct artifact from `screenshot_before`/`screenshot_after` (ADB device captures, Gate F evidence at Stage 4/5). No change to the Evidence Gate Matrix's required/optional evidence lists.
- `refs/contracts-and-artifacts.md`: `context-pack.json` gains top-level `design_tokens: []` / `component_reuse: []` (sparse-rule-compliant, next to `screens`/`states`). Decision Ownership table gains a "Design tokens / component reuse" row. `## MCP mapping` table in `refs/auth-bootstrap.md` splits the old single "Figma REST API" row into MCP tools (no token) + REST fallback (PAT).
- `refs/playbooks.md`: playbook 2 ("Weak Jira + partial Figma") gains the MCP-first self-check step.

## v4.13.0

### Added

- **Global ADR ledger** (`SKILL.md`, `refs/contracts-and-artifacts.md`, `refs/stage-contracts.md`, `refs/compliance-policy.md`, `docs/ai/decisions/0000-template.md`, `docs/FLOW.md`, `README.md`): ADRs move from per-task `docs/ai/tasks/{task_id}/decisions/ADR-NNNN-<slug>.md` to a **global, sequentially-numbered, immutable** ledger at `docs/ai/decisions/ADR-NNNN-<slug>.md`, with a new auto-created `docs/ai/decisions/README.md` index (same lazy-create pattern as `status.json`). Stage 2.5 now checks the index for an existing covering `Accepted` ADR before creating a new one — link to it (`adr_required: false, reason: "covered by ADR-NNNN"`) or supersede it (`supersedes:`/`superseded_by:`) instead of duplicating. Numbering is derived by reading the highest existing `ADR-NNNN` and incrementing (no counter file). An `Accepted` ADR is never hand-edited in place — new hard rule #25 and compliance-policy §3 item 15 make this explicit.
- **Persistent architecture knowledge base** (`SKILL.md`, `refs/contracts-and-artifacts.md`, `refs/stage-contracts.md`, `refs/compliance-policy.md`, `templates/architecture-domain.md` (new file), `docs/FLOW.md`, `README.md`): new global, domain-organized, **updated-in-place** folder `docs/ai/architecture/<domain>.md` (+ auto-created `README.md` index) — unlike everything else under `docs/ai/tasks/`, this is not a per-task snapshot. Domain names are project-specific (e.g. `networking.md`, `billing.md`), not fixed by the skill. Stage 7 creates-or-updates a domain file **iff** `adr_required: true` OR `module_impact_chain.estimated_build_scope` is `local-chain`/`full-project` OR `change_type: architecture_change` — otherwise AUTO-SKIP (most tasks never touch it; `workflow_mode` is deliberately not part of the trigger). Updates are **section-level patches** (rewrite only the affected `##` section(s), append one row to a trailing `## Change Log`), never a whole-file rewrite.
- `refs/contracts-and-artifacts.md`: new §§ 4b (decisions/README.md schema), 4c (numbering allocation rule), 4d (duplicate-ADR detection procedure), 4e (architecture-domain schema + trigger), 4f (architecture/README.md schema). Ownership rules table gains 4 new global-path rows. Gate D.5 and Gate G gain required items for the two new checks so a task cannot close Stage 7 without evaluating them.
- `refs/compliance-policy.md`: Stage compliance matrix gains "Stage 2.5 duplicate-ADR check" (MANDATORY) and "Stage 7 architecture-doc update" (AUTO-SKIP, condition given). §6 Task isolation rule gains a second "shared global paths" category — writable only by Stage 2.5/Stage 7 of the *active* task (not Stage-(-1)-only like the existing global paths), explicitly patching the wording that would otherwise forbid these writes under hard rule #18.

### Migration note

Projects with pre-existing per-task ADRs from before v4.13.0 should be offered a one-time migration into the global ledger the next time Stage 2.5 or Drift Check runs — ask first (CONFIRM-SKIP style), never migrate silently.

## v4.12.0

### Added

- **Understand-Anything as primary architecture map** (`SKILL.md`, `refs/*.md`, `templates/*`, `docs/FLOW.md`, `.gitignore`): [Understand-Anything](https://github.com/Egonex-AI/Understand-Anything) (`/understand`, `.understand-anything/knowledge-graph.json`) is now checked **first** at Stage -1 for the architecture-map lane. Graphify becomes the **fallback** — only checked/used when Understand-Anything's plugin/skill is not installed and `.understand-anything/knowledge-graph.json` does not exist. Lane D renamed from "Graphify" to "Architecture Map (Understand-Anything primary, Graphify fallback)".
- `templates/tooling-preflight.sh`: new Understand-Anything detection block (plugin search under `.claude/plugins`, `.understand-anything/knowledge-graph.json` presence) in both `--json` and markdown modes. `preflight.json` gains `tools.understand_anything` and a new `architecture_map` object (`active_tool`, `understand_anything_graph_present`, `graphify_report_present`, `graphify_json_present`) replacing the old Graphify-only `graph` object. Non-blocking gap renamed `graphify_missing`/`graph_report_missing` → `architecture_map_missing`/`architecture_map_graph_missing`.
- `refs/contracts-and-artifacts.md`: `context-pack.json → tooling_readiness.graphify` replaced with `tooling_readiness.architecture_map { active_tool, state }`. `owner:` enum gains `understand-anything`. Decision Ownership and stage-trigger tables updated to show Understand-Anything as primary owner of architecture impact.
- `refs/sub-agents.md`: Tooling Preflight Auditor YAML contract gains `architecture_map { active_tool, understand_anything, graphify }` replacing the flat `graphify:` block. Graph Impact Reader `source_type` generalized from `graphify` to `architecture-map` with a `tool` field.

### Changed

- All prose referring to "Graphify" as *the* architecture-map check (Stage -1 determine list, Discovery reads, Verify updates, staleness checks, playbooks, `docs/FLOW.md` diagrams) now describes the priority-checked pair: Understand-Anything first, Graphify fallback. Graphify's own behavior when it is the active tool is unchanged.

## v4.11.0

### Changed

- **Replaced AI DevKit with Spec Kit as Lane A** (`SKILL.md`, `refs/*.md`, `templates/*`, `docs/FLOW.md`, `docs/ai/decisions/0000-template.md`, `.gitignore`): Lane A conductor is now [Spec Kit](https://github.com/github/spec-kit) (`specify` CLI). Tooling check switched from `command -v ai-devkit` + `.ai-devkit.json` (file) to `command -v specify` + `.specify/` (directory, produced by `specify init`). Install/update rules now use the real Spec Kit commands: `uv tool install specify-cli --from git+https://github.com/github/spec-kit.git@vX.Y.Z` (or ephemeral `uvx --from git+https://github.com/github/spec-kit.git specify ...`) to install, `specify init --here --integration <agent>` to bootstrap, and `specify self check` / `specify self upgrade` to update. `.specify/memory/constitution.md` (produced by `/speckit.constitution`) is treated as human-approved and must never be hand-edited or silently overwritten.
- All `owner: ai-devkit` artifact-contract fields renamed to `owner: spec-kit`; the `Tooling Preflight Auditor` output contract in `refs/sub-agents.md` renamed `ai_devkit` → `spec_kit`.
- Orchestrator's own `docs/ai/**` artifact contract (requirements, design, planning, ADRs) is unchanged — Spec Kit's native `/speckit.specify`, `/speckit.plan`, `/speckit.tasks`, and `/speckit.clarify` commands may be used as the underlying mechanism for those stages, but the canonical human-reviewed artifact still lives under `docs/ai/tasks/{task_id}/**`.


## v4.10.1

### Added

- **TDD exemption categories** (`refs/compliance-policy.md`): Concrete table defining the only four cases where Gate E.5 CONFIRM-SKIP is reasonable — pure UI pixel/layout tweak (screenshot substitute), legacy untestable code (characterization test required first), pure refactor with no behavior change (existing suite must pass), and spike/investigation (no product code allowed). For each case: why TDD-first is impractical, allowed alternative, and what is still required. Invalid exemption reasons (hard-to-test, time pressure) listed explicitly. Every exemption still writes a structured record to `skip-log.json`.
- **Preflight JSON output** (`templates/tooling-preflight.sh --json`): New `--json` flag emits machine-readable JSON to stdout. Schema: `ready_for_stage_0` (boolean gate), `blocking_gaps` (array), `non_blocking_gaps` (array), `tools` (per-tool status), `graph` (report/json present), `cache` (valid_until, graph_commit). Existing markdown behavior unchanged. Python 3 implementation; runs same checks as bash path.
- **`preflight.json` schema** (`refs/contracts-and-artifacts.md`): Formal schema and agent decision rule added under the preflight artifact section. Rule: use `preflight.json → ready_for_stage_0` for boolean gate decisions; treat `preflight.md` as human-readable only.

### Changed

- `SKILL.md`: Stage -1 run command updated to generate both `preflight.json` (JSON flag) and `preflight.md`; minimal operating algorithm step 3 updated to reference `preflight.json` gate.
- `templates/tooling-preflight.sh`: Added arg parsing for `--json` and `MODE` flags; JSON mode uses Python 3 for structured output; markdown mode is backward-compatible and unchanged.

### Fixed (Codex review — 6 bugs)

- **Bug 1 — circular dependency (High)**: `workflow_mode` was being finalized inside Stage 1.5, which also reads `workflow_mode` to decide whether to AUTO-SKIP — a circular read-before-write. Fixed: `workflow_mode` is now finalized at the **end of Stage 1** (after all sources read). Stage 1.5 only reads the mode; it never writes it. `SKILL.md` Stage 1 body, Stage 1.5 body, minimal algorithm step 8, and `refs/stage-contracts.md` Stage 1 / Stage 1.5 output + state blocks all updated.
- **Bug 2 — Stage 2.5 full bypass (High)**: Compliance matrix had `Stage 2.5 Decision Gate (fast mode) | AUTO-SKIP` with no caveat, violating the hard rule "Decision Gate evaluation always mandatory". Fixed: split into two rows — ADR trigger check is **MANDATORY** regardless of mode; ADR creation + approval is AUTO-SKIP only if no trigger fires. If a trigger fires in fast mode → mode upgrades to governed.
- **Bug 3 — Stage 3 skipped but Stage 4 needs its outputs (High)**: Fast mode sequence previously showed `-1→0→1→2→4`, skipping Stage 3 entirely, yet Stage 4 requires `implementation-plan.md`, `code_owner`, `branch`, and `handoff.md` from Stage 3. Fixed: fast mode now always runs **Stage 3-lite** (implementation-plan.md ≤ 5 tasks, code_owner, branch, minimal handoff.md). Only the design doc and Android memo are skipped. Fast mode sequence in `SKILL.md` corrected to `-1→0→1→2(mini)→2.5-lite→3-lite→4→5(lite)`.
- **Bug 4 — Stage 6 Karpathy contradiction (Medium)**: Stage 6 CONFIRM-SKIP row implied the entire Stage 6 could be skipped in fast mode, contradicting hard rule "Stage 6 Karpathy diff review: never skippable". Fixed: row renamed to "Stage 6 full QA report" and clarified that Karpathy diff review + Gate G close remain MANDATORY.
- **Bug 5 — handoff_md: skip contradicts hard rule (Medium)**: `artifact_budget.fast.handoff_md: skip` contradicted hard rule #11 (mandatory when code_owner confirmed). Fixed: changed to `handoff_md: minimal` with comment that minimal = code_owner, branch, next step only.
- **Bug 6 — version drift (Low)**: All refs/*.md and docs/FLOW.md still showed `4.10.0` while SKILL.md and CHANGELOG referenced `4.10.1`. Fixed: all files bumped to `4.10.1`.

---

## v4.10.0

### Added

- **Three workflow modes (fast / standard / governed)**: Derived automatically from `complexity_score` + `risk_score`. Fast mode uses sequence -1→0→1→2(mini)→2.5-lite→3-lite→4→5(lite) for small isolated tasks; governed mode is the existing full workflow; standard is everything in between. (Note: fast mode sequence corrected in v4.10.1.)
- **Scoring system**: `complexity_score` (1–10) and `risk_score` (1–10) computed at Stage 0 (preliminary) and finalized at **end of Stage 1** (after all sources read). Written to `context-pack.json` + `session.json`. Mode mapping: complexity ≤ 3 AND risk ≤ 3 → fast; complexity ≤ 7 AND risk ≤ 6 → standard; otherwise → governed.
- **Override rules**: ADR trigger fires → minimum governed; Jira + Figma both present → minimum standard; human explicit request → use as stated; artifact count > 5 ACs in fast mode → auto-upgrade to standard.
- **Artifact budget** (`refs/contracts-and-artifacts.md § Artifact budget`): fast: requirements ≤ 40 lines, design doc skip, implementation-plan ≤ 5 tasks, execution report minimal, handoff minimal; standard: requirements ≤ 120 lines, design ≤ 180 lines, plan ≤ 15 tasks; governed: unrestricted.
- **Fast mode stage skips** (all written to skip-log.json): Stage 1.5 (AUTO-SKIP), Stage 2.5 ADR creation only if no trigger (AUTO-SKIP), Stage 3 design doc (AUTO-SKIP), Stage 6 full QA report (CONFIRM-SKIP — Karpathy still MANDATORY).
- **`preliminary_mode`** field in `session.json` (set at Stage 0); **`workflow_mode`**, **`complexity_score`**, **`risk_score`**, **`mode_reasons`**, **`mode_override`** fields in `context-pack.json` and `session.json`.
- **Hard rule #24**: mode gates artifact depth; mode can only be upgraded, never downgraded without human confirmation.
- **Section 14 "Workflow modes"** in `docs/FLOW.md`: preliminary scoring flow, mode stage diagrams for fast / standard / governed, upgrade/downgrade rules.

### Changed

- `SKILL.md`: version → 4.10.0; added "Workflow Modes" section with scoring tables, mode mapping, fast-mode skip table, override rules; updated Stage 0 (preliminary_mode), Stage 1.5 (finalize scores), Stage 3 (fast mode lite note); updated minimal operating algorithm step 5 and step 8.
- `refs/contracts-and-artifacts.md`: context-pack.json schema adds `preliminary_mode`, `complexity_score`, `risk_score`, `workflow_mode`, `mode_reasons`, `mode_override`; session.json schema adds same; adds `## Artifact budget` section; Gate E split into mode-specific requirements.
- `refs/compliance-policy.md`: 4 new mode-based rows in compliance matrix (fast-mode AUTO-SKIP for Stage 1.5, 2.5, 3 design, Stage 6 CONFIRM-SKIP); mode downgrade added to CONFIRM-SKIP table; never-bypass item 14 added; 3 new violations for mode enforcement.
- `refs/stage-contracts.md`: Stage 0 output/state adds `preliminary_mode`; Stage 1.5 output/state adds `workflow_mode`, `complexity_score`, `risk_score`; session.json schema updated with mode fields.
- `docs/FLOW.md`: version → v4.10.0; preliminary mode scoring block added to Stage 0 diagram; Section 14 "Workflow modes" added.
- All `refs/*.md` version headers: 4.9.0 → 4.10.0.

---

## v4.9.0

### Added

- **Executable implementation plan** (`docs/ai/tasks/{task_id}/planning/implementation-plan.md`): Stage 3 now produces a per-task plan with exact files, exact test commands, expected outputs, and commit messages — no placeholders allowed.
- **Gate E.5 — per-task TDD gate**: RED evidence (`evidence/red-<task-id>.txt`) must exist before any product code is written for that task. Cannot be bypassed; CONFIRM-SKIP only with explicit human approval.
- **Android TDD mapping** in Stage 4: `change_type` → test-first target (`logic` → unit test, `ui` → Compose semantics test, `database` → `MigrationTest`, `network` → contract test, etc.).
- **Per-task TDD loop** in Stage 4: RED → GREEN → module tests → refactor → commit → spec-compliance review → quality review → next task.
- **Spec-compliance review before quality review**: spec-compliance (does it meet acceptance criteria?) is always done before quality/Karpathy review — order is enforced and non-reversible.
- **"Do not use this skill when"** section in `SKILL.md`.
- **Gate E.5** added to gate log, hard stop points, and compliance matrix.
- `tdd_evidence_complete: true` field in Stage 4 `state_on_complete`.

### Changed

- `SKILL.md`: version → 4.9.0; description rewritten to triggering-conditions only (superpowers pattern); Stage 3 mandates `implementation-plan.md`; Stage 4 rewritten with Android TDD Iron Law and per-task loop.
- `refs/stage-contracts.md`: Stage 3 `output_produces` adds `implementation-plan.md`; Stage 4 `input_requires` adds it; Stage 4 `output_produces` adds RED/GREEN evidence and per-task review records.
- `refs/compliance-policy.md`: 4 new MANDATORY rows (implementation-plan.md, Gate E.5 RED, GREEN, spec-compliance review); TDD CONFIRM-SKIP row added; never-bypass items 12–13 added; Gate E.5 in gate log example; 3 new violations.
- `docs/FLOW.md`: Stage 4 diagram updated with per-task TDD loop block; hard stops renumbered with Gate E and Gate E.5 entries.
- All `refs/*.md` version headers: 4.8.0 → 4.9.0.

---

## v4.8.0

### Added

- **`handoff.md` artifact** (`docs/ai/tasks/{task_id}/handoff.md`): generated at Stage 3 when `code_owner` is confirmed; updated on every Stage 4 interrupt. Gives any incoming developer a full snapshot of task state without reading session.json.
- **Project-level `status.json`** (`.project-orchestration/status.json`): global dashboard of all active tasks — `task_id`, `stage_reached`, `assignee`, `branch`, `pr_url`, `blocker`. Updated on every stage transition.
- **`assignee`, `handoff_to`, `branch`, `pr_url`** fields in `session.json`.
- **Graphify time-based staleness check**: two conditions now required — commit hash match AND `built_at + stale_after_days > now`. Catches projects with many small commits.
- **Hard rules 21–23**: handoff.md mandatory, status.json mandatory on every transition, single-task scope per session.
- **QUICKSTART.md Step 4**: handoff workflow with "dừng lại, bàn giao cho dev-b" and "resume task" instructions.

### Changed

- `refs/stage-contracts.md`: Stage -1 initializes `status.json`; Stage 3 produces `handoff.md` + sets `assignee`/`branch`; Stage 4 interrupt state mandates `handoff.md` update; Stages 5–7 update `status.json`.
- `refs/compliance-policy.md`: Stage 3 `handoff.md` MANDATORY row; Stage 4 interrupt mandatory rows; `status.json` and `handoff.md` in never-bypass list (items 10–11).
- `docs/FLOW.md`: `handoff.md` block in Stage 3; INTERRUPT/HANDOFF PATH box in Stage 4; Section 13 Handoff workflow added.
- All `refs/*.md` version headers: 4.7.0 → 4.8.0.

---

## v4.7.0

### Added

- **Stage 2.5 Decision Gate / ADR-lite** in `SKILL.md`, `refs/stage-contracts.md`, `refs/compliance-policy.md`, and `refs/contracts-and-artifacts.md`.
- **Stage 7 Docs/decision finalization** for ADR status updates, Task Changelog, and drift checks before close.
- **Task History Relevance Gate** at Stage 0: default skip for unrelated new tasks, metadata-only scan for continuation signals, and full history read only for explicit continuation or medium/high overlap.
- **`docs/ai/decisions/0000-template.md`**: global ADR-lite template for Android decisions.
- **Artifact version headers** for preflight, context-pack, requirements, Android memo, design, ADR-lite, and execution artifacts.
- **Affected Areas checklist** for requirements and design.
- **Decision Ownership matrix** mapping Android concern areas to owner lanes and required evidence.
- **AI-authored artifact rules**: human approval for requirements, facts vs assumptions, conflict preservation, ADR creation, and evidence-required success.

### Changed

- `SKILL.md`: version → 4.7.0; stage order now `-1 → 0 → 1 → [1.5] → 2 → 2.5 → 3 → 4 → 5 → 6 → 7`.
- `README.md`: version → 4.7.0; file map and change table synced with task-scoped storage and ADR-lite governance.
- `docs/FLOW.md` and all `refs/*.md` version headers synced to 4.7.0.

## v4.6.0

### Added

- **Compliance Policy** (`refs/compliance-policy.md`): stage compliance matrix, confirmation protocol, never-bypassable rules, skip-log audit trail, stage order enforcement, and task isolation rules.
- **Task-scoped storage** under `.project-orchestration/tasks/{task_id}/` and `docs/ai/tasks/{task_id}/`.

## v4.5.0

### Added

- **Gradle Module Impact Analyzer** worker.
- **Evidence Gate Matrix** keyed by `context-pack.json → change_type`.
- **Stage Output Contracts** (`refs/stage-contracts.md`) for typed inputs, outputs, interrupt state, and resume entry points.

## v4.4.0

### Added

- **Serena Code Analysis Worker** (`refs/sub-agents.md` — new "Code Analysis workers" category):
  - Symbol-level LSP queries via `get_symbols_overview`, `find_symbol`, `find_implementations`, `find_referencing_symbols`, `find_declaration`, `get_diagnostics_for_file`.
  - Activation is **agent-decided** based on per-stage conditions — no manual trigger needed.
  - **Mandatory** check: Stage -1 preflight (always non-blocking).
  - **Agent-decided** tools: `get_symbols_overview` (Discovery, graph_impact ≥ medium); `find_symbol` / `find_implementations` / `find_referencing_symbols` (Clarification, per trigger); `get_diagnostics_for_file` (Verify, kotlin-ls stable only).
  - **Code-owner request only**: `find_declaration` (Stage 4 advisory).
  - **Never called by agent**: `rename_symbol`, `replace_symbol_body`, `insert_*`, `safe_delete_symbol`, all `jet_brains_*` mutation tools.
  - **Dev-decided**: JetBrains backend (Android Studio IDE engine, opt-in only; agent uses LSP default).
  - Kotlin LS stability gate: diagnostics disabled until dev confirms `kotlin_ls_stable: true`.
  - YAML output contract defined; feeds `context-pack.json → dependencies`, `facts`, may upgrade `graph_impact`.
  - Install command (bootstrap/update if approved): `uv tool install oraios-serena`.

- **`refs/provisioning-preflight.md`**: new `## Serena` section — decision table, backend note, Kotlin LS stability note, blocking rule (always non-blocking).

- **`templates/tooling-preflight.sh`**: ⑧ Serena parallel check — `uv` presence + `uvx serena --version`; prints LSP default note + Kotlin LS pre-alpha caveat.

- **`templates/preflight-report.md`**: new `## Serena` section template.

- **`examples/preflight-report.example.md`**: filled Serena section with realistic data.

- **`refs/clarification-workflow.md`**: Code Analysis Worker activation rules in Stage 1.5 — per-trigger table; Serena YAML outputs included in Gate C exit criteria.

- **`refs/playbooks.md`**: all 7 playbooks updated with `[Serena: agent]` / `[Serena: code-owner request]` / `[Serena: optional]` annotations per stage.

- **`refs/contracts-and-artifacts.md`**: `tooling_readiness.serena` field in context-pack schema; Gate -1 and Gate C updated; `## Serena` in preflight report required sections.

- **`SKILL.md`**: version 4.4.0; Serena in TL;DR; hard rule #15 (no mutation tools); `serena-code-analysis` in metadata workers; Serena activation matrix table in Sub-agents section; `### Serena` in Tool action rules.

### Changed

- All `refs/` version headers: 4.3.0 → 4.4.0.
- `README.md`: version → 4.4.0; changelog table updated with v4.4.0 row.

---

## v4.3.0

### Added

- **QUICKSTART.md**: new file — 3-step quick start for humans; ref-load tier table; key files; common commands.
- **`templates/tooling-preflight.sh`**: rewritten with parallel bash checks (7 checks run concurrently via background jobs + temp files); auth token presence check; memory cache read (`tooling-cache.json`, `session.json`).
- **Local memory layer** (`.project-orchestration/memory/`):
  - `tooling-cache.json` — 24h TTL cache of Stage -1 results; skip preflight if `valid_until` in future AND `graph_commit` matches HEAD.
  - `session.json` — interrupted-task resume state (task_id, stage_reached, stage_status, code_owner, requirements_approved).
  - `graph-stamp.json` — Graphify freshness tracking (built_at, commit_sha, god_nodes, component_count).
- **`refs/contracts-and-artifacts.md`**: local memory schemas section (tooling-cache, session, graph-stamp); `graph_impact: low|medium|high` field in context-pack with Stage 5 skip guidance; sparse format rule for context-pack.
- **`SKILL.md` § Activation**: trigger phrases section so agents know when to load the skill.
- **`SKILL.md` § When to load refs**: LIGHT/MEDIUM/HEAVY/FULL tier table — lazy-load refs on demand.
- **`SKILL.md` § Minimal operating algorithm**: step 2 cache check + session resume; step 5 ref tier determination; step 12 `graph_impact`-gated Graphify update.
- **Stage -1 cache-first path**: read `tooling-cache.json` before running any tool checks; write cache after preflight completes.
- **Stage 5 `graph_impact` skip condition**: if `graph_impact` is `low`, skip `/graphify . --update`; record skip reason in execution report.

### Changed

- All `refs/` version headers: 4.2.7 → 4.3.0.
- `SKILL.md`: version → 4.3.0; directory layout added `.project-orchestration/memory/`; Stage -1 added cache check + `bash templates/tooling-preflight.sh` explicit call.
- `README.md`: version → 4.3.0; file map added `QUICKSTART.md` + memory dir; What changed table added v4.3.0 row.
- `docs/FLOW.md`: Stage -1 block updated — auth init → cache HIT/MISS branch → session resume offer → provisioning mode → parallel checks → apply actions.

---

## v4.2.8 — Doc sync

### Changed (doc-only, no behavior change)

- `SKILL.md`: version → 4.2.7; description updated; TL;DR rewritten; "What changed" table complete for v4.2.0–4.2.7; hard rule #14 (auth); Minimal operating algorithm 11 steps with auth; directory layout added `.agent-auth.yaml`.
- `README.md`: version → 4.2.7; file map added `refs/auth-bootstrap.md` + `templates/agent-auth.example.yaml`; What changed → table format.
- `templates/preflight-report.md`: added section `## Auth`.
- `examples/preflight-report.example.md`: added section `## Auth` with realistic sample data; added "Tokens to request" to Decisions.
- `refs/contracts-and-artifacts.md`: version → 4.2.7; Gate -1 added auth init requirement; preflight schema added `## Auth`; context-pack added `auth_status` field.
- `refs/sub-agents.md`, `refs/provisioning-preflight.md`, `refs/playbooks.md`, `refs/clarification-workflow.md`: version → 4.2.7.
- `docs/FLOW.md`: version header → 4.2.7.

---

## v4.2.7

### Added

- `refs/auth-bootstrap.md`: new ref file — single source of truth for auth management.
  - Step 1: initialize auth file at Stage -1 (auto-create if not present).
  - Step 2: just-in-time token check per tool (Jira, Confluence, Figma, GitHub) — prompt user when missing, save to file.
  - Step 3: credential resolution (Level 1/2/3) by project key prefix.
  - Step 4: save token securely; do not log to screen or report.
  - MCP mapping table: which token is used for which MCP tool.

### Changed

- `templates/agent-auth.example.yaml`: added MCP provider comment for each tool; removed manual copy instructions (skill auto-creates the file).
- `refs/provisioning-preflight.md`: replaced auth check section with reference to `refs/auth-bootstrap.md`; just-in-time model made explicit.
- `refs/sub-agents.md`: added `Required auth` for Jira Reader, Confluence Reader, Figma Reader.
- `refs/clarification-workflow.md`: replaced inline credential resolution with reference to `refs/auth-bootstrap.md`.
- `SKILL.md`: added `refs/auth-bootstrap.md` to metadata refs; Stage -1 loads auth-bootstrap Step 1 at the start.
- `docs/FLOW.md`: Stage -1 added Auth init block; Stage 0 updated credential resolution to just-in-time.

---

## v4.2.6

### Changed

- `docs/FLOW.md`: complete rewrite fully reflecting v4.2.5.
  - Section 2 (Stage -1): added check ⑥ auth to parallel checks; separated branches [A-D] done vs [E-J] continue.
  - Section 3 (Stage 0): added credential resolution step before fetching links.
  - Section 4 (Stage 1): fixed diagram auto-follow; merged Mode A + Mode B into shared parallel block.
  - Section 7 (Auth): new diagram showing Level 1/2/3 + resolve flow.
  - Section 8 (Playbooks): added auth check to all playbook flows.
  - Section 9 (Worker matrix): added `auto-follow` row for Jira Reader.
  - Section 12 (Hard stops): separated 8 stop points clearly; added WARN for auth missing.

---

## v4.2.5

### Added

- `.gitignore`: covers `.agent-auth.yaml`, `.DS_Store`, and agent runtime output dirs.
- `templates/agent-auth.example.yaml`: auth config template with 3 levels:
  - **Level 1** workspace (default Jira project prefix)
  - **Level 2** tool credentials (Atlassian, Figma, GitHub)
  - **Level 3** per-project overrides (multiple Atlassian instances)
- `refs/provisioning-preflight.md`: auth credentials check at Stage -1 — detect `.agent-auth.yaml`, record in preflight report, warn if missing when external links are present.
- `refs/clarification-workflow.md`: credential resolution rule — match ticket key prefix with `projects[]` override before using top-level credentials.
- `docs/FLOW.md`: added check ⑥ `.agent-auth.yaml` to Stage -1 parallel checks.

---

## v4.2.4

### Changed

- `refs/sub-agents.md` Jira Reader: added **auto-follow rule** — after reading a ticket, immediately fetch all `linked_docs` and `linked_designs` using the matching reader (Confluence Reader, Figma Reader, Doc Reader, or Jira Reader). One level deep only.
- `refs/clarification-workflow.md` Jira section: added auto-follow note inline.
- `docs/FLOW.md` Stage 1: updated Discovery diagram to show auto-follow branch.

---

## v4.2.3

### Added

- `docs/FLOW.md`: complete ASCII flow diagram covering all use cases.
  - Entry point decision tree (10 task types)
  - Stage -1 provisioning mode selection
  - Stage 0 source mode derivation (A/B/C)
  - Stage 1.5 clarification with worker activation per mode
  - Clarity score → outcome mapping
  - All 10 playbook flows (A–J)
  - Source mode × worker activation matrix
  - Graphify trigger map per stage
  - Parallel vs serial rule summary
  - Hard stop points list
- `README.md`: added `docs/FLOW.md` to file map.

---

## v4.2.2

### Added

- `refs/clarification-workflow.md`: **Source integrations** section.
  - Jira, Figma, Confluence are **link-driven** — no upfront config required.
  - Agent activates source readers only when developer provides a link.
  - Source mode derivation table (A / B / C) based on what developer provides.
- `SKILL.md` Stage 0: intake records developer-provided links and derives source mode.

---

## v4.2.1

### Changed

- README.md slimmed to human-facing overview only; removed content duplicated from SKILL.md.
- SKILL.md: added explicit `→ Load refs/<file>.md` instructions per stage — agent no longer has to guess when to load which ref.
- SKILL.md: added Sub-agents summary table with link to `refs/sub-agents.md`.
- SKILL.md: Stage 1.5 trigger replaced with binary checklist (6 measurable conditions).
- SKILL.md: Mode C now has an escape hatch for clearly bounded single-file tasks (treat as Mode B).
- All `refs/*.md` files now carry a `Skill version` line for drift detection.

---

## v4.2.0

### Added

- Stage -1 Tooling Preflight before Stage 0 Intake.
- Provisioning modes: `audit`, `bootstrap`, `update`, `refresh-graph`, `force-reinstall`.
- Install/update decision rules for Spec Kit, Android CLI, Android skills, Graphify, and Karpathy guidelines.
- `refs/provisioning-preflight.md`.
- `templates/preflight-report.md`.
- `templates/tooling-preflight.sh`.
- `examples/preflight-report.example.md`.
- Preflight artifact contract for `.project-orchestration/reports/preflight.md`.
- Graphify freshness policy.

### Changed

- README updated to v4.2.
- SKILL metadata updated to `4.2.0`.
- Stage model now starts with Tooling Preflight.
- Playbooks now include provisioning mode and preflight requirements.
- Contracts now include Gate -1.

### Safety

- Default provisioning mode is `audit`.
- No install/update/reinstall/rebuild unless explicitly requested.
- Existing `CLAUDE.md` must not be overwritten silently.
- Android skill names must not be guessed.
- `graphify-out/**` must never be hand-edited.
