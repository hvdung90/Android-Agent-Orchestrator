---
artifact: skill-adr
status: accepted
---

# ADR-0003 — Autonomous run mode next to the Dev-run mode

Status: Accepted
Date: 2026-12-31
Owner: repository owner (the push exception in decision 3 accepted explicitly on 2026-12-31)
Supersedes: ADR-0002 decisions 1 and 4 in part (only for `run_mode: auto`)

## Context

AAO assumes a Dev sits next to the agent. An agent started by a Jira assignment on a cloud machine breaks that in five places:

1. State lives in a gitignored folder and dies with the machine, including the count of failed fix rounds.
2. Hosted agents deliver by pushing a branch and opening a draft PR; hard rule 15 forbids any push.
3. The rules are instructions. Nothing outside the agent enforces them.
4. Nobody is there to answer in the session, and anyone in a chat channel can reply.
5. Credentials and the Android toolchain are not those of a Dev's machine.

## Decision

1. **Two run modes, one workflow.** `run_mode` is `dev` (default, unchanged) or `auto`. Stages, evidence, triggers and limits are the same. `auto` needs both `AAO_RUN_MODE=auto` set by the operator and `.aao/autonomous.json` with `enabled: true` on the base branch. One without the other stops the run.
2. **Only FAST tasks are implemented in `auto`.** `standard` and `governed` stop after analysis and the plan; a Dev takes over.
3. **Narrow push exception.** In `auto` the agent may commit and push its own work branch, only through `scripts/auto_run.py push`, then open a **draft** PR. It never pushes another branch, forces, merges, marks a PR ready, tags or releases.
4. **State is saved on a side branch** per task (`claude/aao-state/`, apart from work branches in `claude/aao/`). The push is a plain fast-forward, so a second writer is refused. A Dev who takes over saves once and the agent can no longer save or push through the helper.
5. **Questions are recorded, one at a time.** Chat may carry a clarification. An approval, or a change to acceptance criteria, must be on Jira or the PR.
6. **The policy is read from the base branch**, in the helper and in CI, so a change cannot widen its own permission.
7. **The real boundary is on the server**: the agent's account can write only its own branches, the base branch requires a human review and the CI guard. The helper is a check the agent runs on itself.

## Alternatives

- Let the agent push whenever the platform can — rejected: no limit on scope and no evidence behind the PR.
- Commit `.project-orchestration/` on the work branch — rejected: it would end up in the product PR.
- Keep state only in Jira or Slack — rejected: neither holds unfinished code, and they need a different connector per platform.
- Block `git push` with a local hook — rejected as the boundary: easy to get around; branch rules are not.

## Consequences

- Positive: a lost machine loses at most the work since the last save; a Dev and an agent can hand a task over in either state.
- Negative: `auto` takes only small changes that a local JUnit test can prove; UI-only changes go to a Dev.
- Negative: task state, including the brief and unfinished code, is pushed to the app repository. Do not use this in a public repository.
- Follow-up: Mobile AI Delivery Workflow v0.4 still says AI never pushes; its page needs the same exception before the first autonomous run.
- Not solved here: starting from Jira, the Slack connection, and an Android build image. They belong to the trial.
