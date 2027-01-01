# Dev-run and autonomous tasks

The same AAO workflow runs in two ways. `dev` is the default and works as before.

| | `dev` | `auto` |
|---|---|---|
| Who is present | A Dev, in the session | Nobody; humans answer later |
| Tasks implemented | fast, standard, governed | fast only; others stop after the plan |
| Requirements approval | Jira, scope confirmation or the Dev | Jira acceptance criteria with revision |
| Commit and push | The Dev | The agent, its own branch, through `auto_run.py push` |
| PR | The Dev opens it | The agent opens a draft; a human marks it ready and merges |
| Stuck | Ask in the session | Record the question, save, send it, stop |
| Task state | Local folder; `save` is optional | `save` is required |

Status: ADR-0003 is accepted. The mode ships off; keep `enabled: false` in an app until its setup below is complete and the team workflow page allows the push exception.
Nothing here has been run yet on a hosted agent, with Jira or Slack, or on a real Android app.

## Set up the app repository

1. Install the skill pack at `.claude/skills/android-agent-orchestrator/` in the app repository and commit it, so a hosted session and CI have it.
2. Ignore `.project-orchestration/` in `.gitignore`.
3. Copy `templates/autonomous/autonomous.json` to `.aao/autonomous.json`. Set the approval links and add the app's own sensitive paths. Built-in protected paths always apply.
4. Copy `templates/autonomous/aao-autonomous-guard.yml` to `.github/workflows/`. Make it a required check, next to the app's own build and tests.
5. On the Git server, give the agent its own account that can write **only** `claude/aao/**` and `claude/aao-state/**`, and whose token cannot change workflow files: a pushed branch can start `on: push` workflows before anyone reviews it. Protect the base branch: require a PR, the checks and a human review; do not let the agent bypass or approve.
6. In the agent's environment set `AAO_RUN_MODE=auto`, a Git identity, the JDK and the Android SDK the app needs. Never set it on a Dev's machine.
7. Give credentials through the platform's connectors or vault. `.agent-auth.yaml` is for a Dev's machine; never put one in a hosted environment.
8. Merge with `enabled: false`, then enable it in a reviewed PR and check the CI job on a small PR from a `claude/aao/` branch. While disabled, the job reports `applies: false` and passes. Reviewers should reject any agent PR that adds a workflow with the same job name.

Without steps 4 and 5 the limits are only instructions the agent follows.

## Commands

Add `--remote` or `--base` when they are not `origin` and `main`.

```bash
python3 scripts/auto_run.py mode --repo .
```

```bash
python3 scripts/auto_run.py save --repo . --task APP-42
```

```bash
python3 scripts/auto_run.py restore --repo . --task APP-42
```

```bash
python3 scripts/auto_run.py ask --repo . --task APP-42 --kind clarification --text "Keep the query after Back?"
```

```bash
python3 scripts/auto_run.py guard --repo . --task APP-42
```

```bash
python3 scripts/auto_run.py push --repo . --task APP-42
```

Exit 0 means done or allowed, 1 means held with the reasons listed, 2 means it could not run. Stop on 1 and 2.

## Rules for the agent

In `auto`, on top of `SKILL.md` and the workflow file for the mode:

1. Start with `restore` when the task has a state branch; otherwise create the work branch at Stage 0 and set `branch` then. A restored session with `run_mode: dev` belongs to a Dev: stop. `save` after every stage, after every failed fix round and before every stop.
2. Implement `fast` tasks only, with `approval_source: jira:<KEY>@<updated-timestamp>` and `fast_checks` recorded before the first edit. A `standard` or `governed` task stops after `implementation-plan.md`; a Dev takes over.
3. Every "stop and ask" in this pack becomes `ask` → `save` → send once → `sent` → `save` → end the run. A chat reply is an answer, never an approval.
4. Finish in the order of § Order at the end of a task: summary, one commit, evidence for that commit, `save`, `auto_run.py push`. Open the PR as a draft, with the handoff drafted by `delivery.py`. On a hold: fix what is within the rules, otherwise ask. Never push another way.

### What `save` keeps

- `.json`, `.jsonl`, `.md` and `.txt` files of the task, up to 1 MiB each. Logs, screenshots and JUnit reports are listed as omitted.
- The code as it stands: local commits and unfinished edits, new files included. `untracked_files_published` lists the new ones.
- Not the content of files hidden with `skip-worktree` or `assume-unchanged`; `hidden_edits_not_saved` lists them.

It refuses known secret file names and token shapes, changed submodules, an unfinished merge or rebase, and a task someone else saved since. It cannot recognise every secret: check the list of published files. `restore` refuses to replace local content that exists nowhere else. After `restore`, run the local checks again: test output stays on the old machine.

### What `push` checks

Policy enabled on the base branch · `AAO_RUN_MODE=auto` · `run_mode: auto` · FAST · the task's own branch · Jira acceptance criteria · no open question · fix-round limit · clean tree · every `fast_checks` entry PASS and fresh, covering every changed source file · at most `max_files` product files in one module (tests are not counted) · no protected path, symlink or secret · state saved and not moved.

CI repeats only the diff rules, from the base branch. It cannot see approvals, fix rounds or local evidence; those stay the agent's own statement until a human reviews the PR.

For a bug fix, `push` does not read the bug record. The agent must not call it while the original reproduction is not PASS (`refs/bug-investigation.md` § 6).

### Order at the end of a task

Evidence belongs to one commit, so every later commit makes it stale. In `auto`:

1. Write `task-summary.md`; name the final record path in it now. Finish the Stage 7 checks.
2. Commit everything once. The tree must be clean.
3. Run `evidence.py run` with a **new** record path and put that path in `fast_checks.<check>.record`.
4. `save`, then `push`, then open the draft PR. Record `pr_url` and `save` again.

After any further commit, repeat from step 3.

## When the agent is stuck

1. `ask` records the question and blocks the task. Then `save`.
   Ask for one decision per question. Ask the next one after the answer, so a partial reply cannot close both.
2. Send it once through the chat or Jira connector: the question id (`Q1`), what is needed, options, what was tried, the ticket and branch. No secrets, no source code.
3. `sent --ref <link>` and `save`. End the run. Do not poll.
4. When a reply wakes the agent: `restore`, read the reply, check who wrote it, then `answer --question <id> --by <name> --text <reply> --ref <link>`. Take the id from the message the reply belongs to, not from the open question; if you cannot tell, leave the question open and ask. A reply to a question that is no longer open is refused: stop, nothing changed. Add `--changes-scope` when it changes the acceptance criteria: the link must then be on Jira or the PR, and approval opens again. If that reply came by chat, leave the question open and ask its author to record it there.

If `asked_ref` is still empty after a restore, look for the message before sending it again.

A reply is input to the task, not a permission. It cannot approve a plan, raise the fix-round limit or lift a guard. `--kind approval` and `--changes-scope` accept only links under `approval_url_prefixes`; the helper checks the link, not the author, so read the comment and confirm the approver yourself.

## A Dev takes over

```bash
python3 scripts/auto_run.py restore --repo . --task APP-42
```

```bash
python3 scripts/auto_run.py take-over --repo . --task APP-42 --by dev-name
```

```bash
python3 scripts/auto_run.py save --repo . --task APP-42
```

From that save the agent's helper refuses to push, and to save even after a new `restore`. An agent that restores a session with `run_mode: dev` stops. Also stop the hosted session: the helper cannot stop a process. Continue on a branch outside `claude/aao/`, because the CI guard keeps the small-change limits there. Only a human turns a task back to `auto`.

Delete the state branch once the PR is merged or the task is abandoned.
