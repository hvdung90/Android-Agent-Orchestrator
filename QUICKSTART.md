# Android Agent Orchestrator — Quick Start

Get from zero to running an Android task in 3 steps.

---

## Step 0 — Install the skill pack at a known version

From a clone of this repository:

```bash
git fetch --tags origin
```

```bash
python3 scripts/install_skill.py --ref origin/main
```

For a release, use its tag instead of `origin/main`; `git tag` lists the ones that exist. Use the same ref for the whole team.

It copies the tracked files of that ref into `~/.claude/skills/android-agent-orchestrator` (tests and CI files left out), records the ref, commit and version in `.aao-install.json`, and moves any existing install to `~/.claude/.aao-skill-backups/` instead of deleting it (outside `skills/`, so it never loads as a duplicate skill). Check what a machine is running at any time:

```bash
python3 scripts/install_skill.py --check --ref origin/main
```

Exit 0 means the installed commit matches; exit 1 prints the installed and expected versions. A hand-copied install has no `.aao-install.json` and always reports a mismatch — reinstall it. Start a new Claude Code session after installing.

---

## Step 1 — Bootstrap tools (first time only)

```
Run templates/tooling-preflight.sh to audit what's installed.
Then tell the agent: "set up agents for this repo"
```

The agent runs Stage -1 in `bootstrap` mode:
- Creates `.agent-auth.yaml` (tokens requested on demand)
- Installs missing tools (Spec Kit, Android CLI, Understand-Anything — or Graphify as fallback — if approved)
- Writes `.project-orchestration/reports/preflight.md`

---

## Step 2 — Start a task

Tell the agent what you want to do:

```
"Implement feature X. Jira: https://<domain>.atlassian.net/browse/ANDROID-42"
"Fix bug: <repro steps>"
"Migrate LoginFragment from XML to Compose"
"Analyze the repo architecture"
```

Prompt templates are available in:

```text
templates/start-task-prompts.md
```

Optionally include links — the agent fetches them automatically:
- **Jira ticket** → reads acceptance criteria + auto-follows linked Confluence/Figma
- **Figma link** → reads screens, states, CTA labels
- **Confluence page** → reads business rules and flows

---

## Step 3 — Review and approve

The agent stops at **Stage 2** and shows you the requirements doc. After approval, Stage 2.5 decides whether an ADR-lite needs a second approval before design.

```
docs/ai/tasks/{task_id}/requirements/<task>.md   ← review this
docs/ai/decisions/ADR-*.md                       ← review if Stage 2.5 requires ADR-lite (GLOBAL, not per-task)
```

Reply `approve` to continue to the decision gate, then design + implementation when no ADR is required or the ADR is approved/deferred.
Reply with corrections to adjust requirements before coding starts.

The requirements doc should also show:
- which features/modules are directly affected,
- which related features must be retested,
- security/performance/accessibility checks required for the change,
- known limitations or follow-ups that are not fully solved by this task,
- Kotlin / Android rule and static-analysis checks when Kotlin product code will change.

---

## Step 4 — Handoff a task (multi-dev)

When **Dev A** needs to stop and hand off to **Dev B**:

```
Tell the agent: "dừng lại, bàn giao cho dev-b"
```

The agent will:
1. Update `docs/ai/tasks/{task_id}/handoff.md` with current state
2. Update `.project-orchestration/status.json` → `assignee: dev-b`
3. Write interrupt state to `session.json`

**Dev B** picks up with one command:

```
Tell the agent: "resume task ANDROID-42"
```

The agent reads `handoff.md` and resumes from the exact interrupted stage.

### Check all active tasks (team view)

```
Read: .project-orchestration/status.json
```

Shows every task: stage, assignee, branch, PR, blocker — in one file.

### Key handoff files

```
docs/ai/tasks/{task_id}/handoff.md        ← full task snapshot for incoming dev
docs/ai/tasks/{task_id}/task-summary.md   ← compact completed-task memory for future tasks
.project-orchestration/status.json        ← all tasks dashboard
```

---

## Ref loading (token-aware)

The agent loads refs only when needed:

| Your task | Refs loaded |
|---|---|
| Small isolated fix (`fast`) | SKILL.md + workflows/fast.md |
| Normal feature (`standard`) | SKILL.md + workflows/standard.md + refs/clarification-workflow.md |
| Bug fix, any mode | + refs/bug-investigation.md |
| Jira/Figma links, not `fast` | SKILL.md + workflows/standard.md + refs/sub-agents.md |
| Migration / AGP / unfamiliar codebase | + refs/playbooks.md + all refs |

Each stage then reads only the ref sections it names (`scripts/read_section.py`).

---

## Key files

```
.agent-auth.yaml                              ← tokens (gitignored, auto-created)
.project-orchestration/status.json            ← all tasks dashboard (gitignored)
.project-orchestration/reports/               ← preflight, execution reports
.project-orchestration/memory/                ← session cache, tooling cache
.project-orchestration/tasks/{task_id}/       ← per-task state + evidence
docs/ai/tasks/{task_id}/handoff.md            ← handoff snapshot for incoming dev
docs/ai/                                      ← all agent-generated artifacts
.understand-anything/                         ← architecture graph (primary tool)
graphify-out/                                 ← architecture graph (fallback tool)
```

---

## Common commands

| Goal | Tell the agent |
|---|---|
| Rebuild architecture graph (Understand-Anything, or Graphify fallback) | "refresh the graph" |
| Update all tools | "update agents" |
| Resume interrupted task | "resume task ANDROID-XX" |
| Full clean reset | "force reinstall agents" |
| Check tool readiness | "audit tools" |
| Hand off to another dev | "dừng lại, bàn giao cho \<dev-name\>" |
| Let the agent commit locally (default: the Dev commits; the agent never pushes) | "commit each task" / "commit once at the end" |
| Keep a task's state off this machine | "save task ANDROID-XX" — needs setup, `docs/autonomous-mode.md` |
| Take a task over from an autonomous agent | "take over ANDROID-XX" — `docs/autonomous-mode.md` |
| View all active tasks | Read `.project-orchestration/status.json` |
| View task handoff state | Read `docs/ai/tasks/{task_id}/handoff.md` |
