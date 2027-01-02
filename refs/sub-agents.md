# Sub-agent Catalog and Dependency Rules

_Skill version: 6.6.0 — update this when SKILL.md bumps a minor or major version._

## Design principle

Sub-agents are workers, not authorities.

They may read, extract, compare, score, or recommend. They do not own final requirements, final design, final provisioning decisions, or product-code edits.

---

## Source readers

### Jira Reader

Required auth (check before running — see `refs/auth-bootstrap.md` Step 2):
- `atlassian.domain`
- `atlassian.email`
- `atlassian.api_token`

```yaml
source_type: jira
feature_id: <ticket key>
summary: <short>
acceptance_criteria: []
linked_docs: []
linked_designs: []
linked_issues: []
status_signals: []
open_questions_found: []
```

**Auto-follow rule:** After extracting the ticket, immediately fetch and run the appropriate reader for each item in `linked_docs` and `linked_designs`:

| Attachment type | Reader to run |
|---|---|
| Confluence page URL | Confluence Reader |
| Figma link | Figma Reader |
| Google Doc / PDF / markdown | Doc Reader |
| Another Jira ticket | Jira Reader (one level deep only) |
| Image / screenshot | record URL in `linked_designs`, do not fetch |

Do not follow links recursively beyond one level. If a linked Confluence page itself links further pages, stop at the first page.

### Confluence Reader

Required auth: `atlassian.domain` + `atlassian.email` + `atlassian.api_token`
(Same token as Jira. If Jira Reader has already authenticated in this session → reuse it and do not ask again.)

```yaml
source_type: confluence
page_title: <title>
business_rules: []
flows: []
constraints: []
decisions_logged: []
unknowns_found: []
```

### Figma Reader

**Access mode:** MCP-first — no token needed if Figma MCP tools are available; PAT+REST is the fallback only. See `refs/clarification-workflow.md` § Figma for the self-check and tool-call sequence, and `refs/auth-bootstrap.md` § Figma Reader for the fallback auth flow.

`design_tokens[]` and `component_reuse[]` are **raw Figma-side findings only** — this reader never checks the target codebase for existing resources; that resolution happens in Android Advisor (`token_reuse_recommendation`) or the Stage 3 Android memo.

**Scope disambiguation (check before you doc):** a Figma page/section/frame can contain multiple distinct layouts. If `get_metadata` surfaces more than one plausible screen-level frame, this reader must not guess or process all of them — match against the task description first; if ambiguous, stop and ask the developer which frame(s) are in scope. `screens[]` below lists only confirmed, in-scope frames; `candidate_frames[]` records frames that were seen but excluded, for transparency. See `refs/clarification-workflow.md` § Figma step 2 for the full procedure.

```yaml
source_type: figma
file_name: <name>
node_id: <frame node-id if scoped>
screens: []
candidate_frames: []          # frames seen in get_metadata but not selected for this task, with reason
components: []
visible_states: [loading, error, empty, success]
cta_labels: []
notes: []
missing_states: []
screenshot_ref: <docs/ai/tasks/{task_id}/discovery/figma/<screen>.png | none>
design_tokens:
  - figma_name: <Figma variable name, e.g. "color/brand/primary">
    category: color | spacing | typography | radius | elevation | other
    value: <raw value from get_variable_defs, e.g. "#1A73E8" | "16px">
    used_on: []              # screen/component names this token appears on
component_reuse:
  - figma_component: <name>
    code_connect_match: <component path from get_code_connect_suggestions | none>
    design_system_match: <result from search_design_system | none>
assets_exported: []          # paths from download_assets, if run
access_mode: mcp | rest_api  # which path this run used
```

### Doc Reader

```yaml
source_type: doc
files_read: []
intent_summary: <short>
scope_signals: []
out_of_scope_signals: []
architecture_constraints: []
open_questions_found: []
assumed_facts: []
```

### Graph Impact Reader

Reads whichever architecture-map tool is active (Understand-Anything checked first; Graphify is the fallback).

```yaml
source_type: architecture-map
tool: understand-anything | graphify | none
graph_available: true | false
graph_path: <A -> B -> C | none>
affected_components: []
god_nodes_touched: []
surprising_connections: []
repo_constraints: []
undocumented_dependencies: []
graph_freshness_note: <fresh | stale | unknown | graph missing>
```

### Gradle Module Impact Analyzer

Activated at Stage 1 Discovery when `graph_impact ≥ medium` OR when affected components span more than one Gradle module. Read-only. Never edits build files.

**Inputs:** active architecture-map output (`.understand-anything/knowledge-graph.json` or `graphify-out/GRAPH_REPORT.md`) affected components list + `settings.gradle[.kts]` module declarations.

**Purpose:** Map architecture-level components to their Gradle module boundaries, derive the full build/test scope, and detect API surface changes that ripple across module boundaries.

```yaml
source_type: gradle-module-impact
trigger: graph_impact >= medium OR cross_module_change detected
modules_scanned:
  - path: <:feature:auth>
    type: feature | core | data | app | lib
    api_surface: true | false      # exposes api() dependencies
modules_affected:
  - module: <:feature:auth>
    reason: <direct change | transitive dependency | api surface consumer>
    change_type: add | modify | delete
    build_required: true | false
    test_scope: unit | integration | instrumented | none
build_order:
  - <:core:network>              # ordered leaf → root
  - <:feature:auth>
  - <:app>
api_surface_broken: true | false  # true = breaking change in api() module
test_scope_modules: []            # modules that must run tests
estimated_build_scope: single | local-chain | full-project
recommendation: <one-line note for code owner and Android CLI>
```

**Output feeds into:** `context-pack.json → module_impact_chain`; Stage 5 Android CLI build command scope.

---

## Analysis workers

### Ambiguity Detector

```yaml
source_type: ambiguity-analysis
ambiguous_items:
  - field: <source field or section>
    issue: <description>
    severity: blocker | major | minor
    example: <quote or reference>
overall_clarity_score: 0-10
recommendation: ready | clarify | block
```

### Conflict Detector

```yaml
source_type: conflict-analysis
conflicts:
  - id: conflict-1
    source_a: <source type + field>
    source_b: <source type + field>
    description: <what differs>
    impact: scope | behavior | api | architecture
    severity: blocker | major | minor
    resolution_options: []
conflict_count: <n>
recommendation: proceed-with-assumption | block-for-decision
```

### Missing-info Detector

```yaml
source_type: missing-info-analysis
missing_items:
  - category: acceptance_criteria | api | state | dependency | metric | rollout | ownership | error_handling
    description: <what is missing>
    severity: blocker | major | minor
    suggested_default: <safe assumption if unblocked>
completeness_score: 0-10
recommendation: ready | clarify | block
```

### State Extractor

```yaml
source_type: state-extraction
states:
  - name: loading | success | empty | error | offline | permission-denied | retry
    source: figma | jira | confluence | doc | inferred
    ui_behavior: <what happens>
    business_rule: <what triggers this state>
    exit_condition: <how user/system leaves this state>
missing_states: []
edge_cases: []
```

### Dependency Impact Analyzer

```yaml
source_type: dependency-impact
direct_changes:
  - component: <name>
    layer: ui | domain | data | infra
    change_type: add | modify | delete
    risk: low | medium | high
indirect_impacts:
  - component: <name>
    reason: <why affected>
    action_needed: monitor | update | test | notify
    user_facing_feature: <feature/screen/flow or none>
migration_order: []
estimated_surface: small | medium | large
features_to_retest:
  - feature: <feature/screen/flow/module>
    reason: <shared state/API/navigation/module dependency>
    risk: low | medium | high
    suggested_test: <unit/integration/instrumented/manual/monitor>
```

---

## Advisory workers

### Research Advisor

```yaml
source_type: research-advisory
question: <research question>
options:
  - name: <option>
    pros: []
    cons: []
    fits_current_stack: true | false
    complexity: low | medium | high
recommendation: <option + rationale>
sources_checked: []
```

### Android Advisor

```yaml
source_type: android-advisory
recommended_api_or_pattern: <name + reason>
do: []
dont: []
migration_sequence: []
compatibility_risks: []
min_sdk_impact: <api level if relevant>
token_reuse_recommendation:
  - figma_token: <figma_name from Figma Reader's design_tokens[]>
    matched_resource: <existing res name | null>
    propose_new_name: <suggested Android resource name, only if no match>
kotlin_convention_scope: []       # e.g. [kotlin-patterns, android-clean-architecture, compose-multiplatform-patterns]
convention_refs_consulted: []     # which of the above were actually loaded/read for this task
kotlin_android_versions:
  kotlin: <version or unknown>
  agp: <version or unknown>
  compose_bom: <version or none>
  compose_compiler: <version or unknown>
  coroutines: <version or unknown>
  min_sdk: <api or unknown>
  target_sdk: <api or unknown>
kotlin_android_rule_checklist:
  - area: android-kotlin-style | kotlin-coding-conventions | android-architecture | compose | coroutines-flow | testing | interop-api | static-analysis
    required: true | false
    references: []
    checks: []
    evidence: <planned evidence path or review row>
```

`token_reuse_recommendation` is populated only when Figma Reader's `design_tokens[]` is non-empty and Android Advisor is activated with codebase read access (Stage 1.5 or Stage 3 memo) to check `res/values/colors.xml`, `dimens.xml`, or `Theme.kt` for an existing match.

`kotlin_convention_scope[]` is computed **once at Stage 3** from the Affected Areas checklist + `change_type` (mapping table in `refs/contracts-and-artifacts.md` § Kotlin/Android convention scope) and written into `implementation-plan.md`'s header — Stage 4's per-task quality review reuses this list, it never recomputes it. Android Advisor consults official Android/Kotlin docs and/or matching companion skill(s) (`kotlin-patterns`, `android-clean-architecture`, `compose-multiplatform-patterns`, `kotlin-coroutines-flows`, `kotlin-testing`) as reference when available, recording which were actually read in `convention_refs_consulted[]`. For Kotlin product-code changes, Android Advisor also emits `kotlin_android_versions` and `kotlin_android_rule_checklist`.

### QA Scenario Advisor

```yaml
source_type: qa-advisory
happy_path_scenarios: []
edge_case_scenarios: []
regression_zones:
  - component: <name>
    risk: <why>
    suggested_test: <test type>
    feature: <user-facing feature/screen/flow>
    required: true | false
automation_candidates: []
security_checks:
  - concern: <auth | permission | storage | logging | network | input-validation | none>
    check: <what to verify>
    required: true | false
performance_checks:
  - concern: <startup | frame-time | memory | database | network | battery | none>
    check: <what to measure or review>
    required: true | false
accessibility_checks:
  - concern: <semantics | focus | contrast | touch-target | none>
    check: <what to verify>
    required: true | false
```

### Rollout/Risk Advisor

```yaml
source_type: rollout-advisory
risk_level: low | medium | high
feature_flag_recommended: true | false
rollout_strategy: full | staged | experiment
metrics_to_monitor: []
rollback_trigger: <condition>
release_notes_draft: <short>
```

---

## Review worker

### Independent Reviewer

Stage 6 in `standard` / `governed` (team tiers M / L). A **new** sub-agent context that did not write the code — never the session that implemented it. Read-only: it may read files and run read-only commands (`git diff`, `git log`, `git show`); it never edits files, runs builds that write outputs into the repo, commits, or reads secrets.

Input — only these, never the implementation conversation or reasoning:
- the approved acceptance criteria with their source (Jira key + revision, or the requirements file);
- `implementation-plan.md`;
- the repo, branch, base revision and head revision (plus, under `commit_policy: no_commit`, the uncommitted work as a `scripts/checkpoint.py` patch — plain `git diff` leaves out staged and new files);
- the evidence summary from `execution.md` (paths to logs, CI links, screenshots);
- the app's `docs/ai/review-checklist.md` at the **base** revision, when it exists, so a change cannot edit the list it is judged by.

**Two questions, two verdicts.** Answer `spec` first: does the change do what was asked, all of it and nothing else? Then `engineering`: is it built well enough to keep? Good code never makes up for a missing AC, and a met AC never excuses a leak or a race. Put each finding under one of them; do not merge or average them.

```yaml
source_type: independent-review
reviewer: subagent | pr_reviewer
base_revision: <sha>
head_revision: <sha | sha+worktree>
review_checklist: <base sha> | absent
checks:
  spec:
    - ac_plan_diff_match        # AC, plan and diff agree; nothing missing, nothing extra
    - expected_values_sourced   # tests assert what the AC or its source says, not what the code returns (pure-refactor: the same tests green before and after)
    - shared_behaviour_kept     # scope and shared contracts unchanged unless planned
    - sensitive_changes_have_approval   # governed: plan_approval present for the touched area
  engineering:
    - errors_lifecycle_concurrency_security_performance
    - simplest_change_that_fits_the_codebase
    - review_checklist_rows     # each row that applies to this diff
findings:
  - axis: spec | engineering
    severity: blocking | major | minor
    location: <file:line>
    impact: <what breaks>
    evidence: <what was observed>
    requested_change: <what to do>
    prevent_by: test | lint | checklist | none   # § From finding to check
scope_checked: <what was and was not reviewed>
verdicts:
  spec: NO_BLOCKING_FINDINGS | CHANGES_REQUIRED | INCOMPLETE
  engineering: NO_BLOCKING_FINDINGS | CHANGES_REQUIRED | INCOMPLETE
verdict: <derived: CHANGES_REQUIRED if either says so; else INCOMPLETE if either says so; else NO_BLOCKING_FINDINGS>
```

The verdict reports what was observed; it never turns an AC into PASS — each AC still needs its own evidence. If no sub-agent can be started, record `independent_review.status: pending_pr_review`: the task may close Stage 7, but `task-summary.md` states that the independent review is still owed (the Dev carries this into the PR description) and the PR is not merge-ready until a human reviewer has done it.

### From finding to check

The same mistake should not need a reviewer twice. At Stage 7, go through the blocking and major findings of this task, and any defect that escaped an earlier one:

1. **Fix it here first.** A finding on this change is fixed in Stage 4; when it is a behaviour, its regression test is part of that fix.
2. **Can a machine catch the next one reliably?** Propose a test or a lint rule (`prevent_by: test | lint`), naming the exact pattern or case it must flag.
3. **Needs judgement?** Propose one row for `docs/ai/review-checklist.md` (`prevent_by: checklist`): a question a reviewer can answer from a diff, when it applies, and the finding it came from. Start the file from `templates/review-checklist.md`.
4. **Neither** (a one-off, a matter of taste): `none`. Do not add rows for minor findings.

List the proposals in `task-summary.md` § Prevention and stop there. **A rule never changes inside the task that suggested it.** The checklist, shared lint or CI configuration, `CLAUDE.md`, the team workflow and this skill pack each change through their own PR that a human approves; the agent prepares one only when asked, never in `run_mode: auto`. When a test or lint rule takes over a checklist row, that PR deletes the row.

---

## Tooling Preflight Auditor

```yaml
source_type: tooling-preflight
mode: audit | bootstrap | update | refresh-graph | force-reinstall
android_cli:
  cli_present: true | false | unknown
  info_available: true | false
  action_recommended: none | install | update | init
android_skills:
  list_available: true | false
  relevant_skills_found: []
  action_recommended: none | find | add | add-all
architecture_map:
  active_tool: understand-anything | graphify | none
  understand_anything:
    plugin_present: true | false | unknown
    graph_present: true | false
  graphify:
    cli_present: true | false | unknown
    package_present: true | false | unknown
    graph_report_present: true | false
    graph_json_present: true | false
  action_recommended: none | install | build | update
karpathy:
  guidance_present: true | false | unknown
  action_recommended: none | install-plugin | append-guidance
blockers: []
warnings: []
tooling_ready: true | false   # tooling scope only; the parent writes the final ready_for_stage_0 into preflight.md
```

---

## Parent-only responsibilities

Only the parent orchestrator may:
- choose provisioning mode,
- approve installs/updates based on user intent,
- publish preflight report,
- merge worker outputs,
- publish canonical requirements,
- select the single code owner,
- close the task.

---

## Allowed parallelism

Allowed in parallel:
- tooling read-only checks,
- source readers (including Gradle Module Impact Analyzer),
- analysis workers,
- advisory workers.

Not allowed in parallel:
- installs/updates that mutate the same tool/config,
- two workers publishing canonical requirements,
- two workers creating code patches on the same task area.
