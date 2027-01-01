#!/usr/bin/env python3
"""Autonomous run mode (ADR-0003): durable state, questions to humans, guarded push.

  mode                 is this run `dev` or `auto`?
  save | restore       task state on the task's own state branch
  ask | sent | answer  one recorded question to a human at a time
  take-over            a Dev takes the task from the agent
  guard | push         check every rule a script can check, then push the work branch

`mode`, `save`, `restore`, `ask`, `sent`, `answer` and `take-over` also serve a Dev.
Exit: 0 done / allowed, 1 held, 2 cannot run. Nothing here merges, force-pushes or
approves. Server-side branch rules stay the real boundary (docs/autonomous-mode.md).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys

import auto_policy
import auto_state
from auto_policy import PolicyError, git, text
import delivery
import fast_session

FIX_LIMIT = 2
JIRA_APPROVAL = re.compile(r"jira:[A-Z][A-Z0-9_]*-\d+@\S+")
KINDS = ("clarification", "approval", "blocker")


def run_mode(policy, environment):
    """`auto` needs both the operator's environment and the repo's own policy."""
    if environment.get("AAO_RUN_MODE", "dev") == "dev":
        return "dev"
    if environment["AAO_RUN_MODE"] != "auto":
        raise PolicyError("AAO_RUN_MODE must be dev or auto")
    if policy is None or not policy["enabled"]:
        raise PolicyError("AAO_RUN_MODE is auto but the base branch does not enable autonomous mode")
    return "auto"


def open_question(session):
    return next((q for q in session.get("questions") or [] if q["status"] == "open"), None)


def replace_question(session, question):
    return [question if q["id"] == question["id"] else q for q in session["questions"]]


def require_url(value):
    if not re.fullmatch(r"https://\S+", value or ""):
        raise PolicyError("--ref must be an https link to the message or comment")
    return value


def ask(session, kind, question):
    if open_question(session):
        raise PolicyError("a question is already open; wait for its answer")
    if not question.strip():
        raise PolicyError("--text is required")
    questions = session.get("questions") or []
    entry = {"id": f"Q{len(questions) + 1}", "kind": kind, "text": question, "status": "open",
             "stage_id": session.get("stage_id"), "stage_status_before": session.get("stage_status"),
             "blocker_before": session.get("blocker"), "asked_at": auto_state.now(), "asked_ref": None}
    return {**session, "questions": [*questions, entry], "stage_status": "blocked",
            "blocker": f"waiting for a human: {entry['id']} ({kind})"}


def sent(session, ref):
    entry = open_question(session)
    if entry is None:
        raise PolicyError("no open question")
    return {**session, "questions": replace_question(session, {**entry, "asked_ref": require_url(ref)})}


def answer(session, policy, question_id, by, reply, ref, changes_scope):
    entry = open_question(session)
    if entry is None:
        raise PolicyError("no open question")
    if question_id != entry["id"]:
        raise PolicyError(f"--question must name the open question, {entry['id']}; a late or repeated reply "
                          "to another question changes nothing")
    if not (by or "").strip() or not reply.strip():
        raise PolicyError("--by and --text are required")
    require_url(ref)
    if entry["kind"] == "approval" or changes_scope:
        prefixes = policy["approval_url_prefixes"] if policy else []
        if not any(ref.startswith(p) and len(ref) > len(p) for p in prefixes):
            raise PolicyError("an approval or a scope change needs a link under approval_url_prefixes (Jira or the PR); chat does not count")
    closed = {**entry, "status": "answered", "answer": reply, "answered_by": by, "answer_ref": ref,
              "answered_at": auto_state.now(), "changes_scope": changes_scope}
    updated = {**session, "questions": replace_question(session, closed),
               "stage_status": entry["stage_status_before"], "blocker": entry["blocker_before"]}
    if changes_scope:
        updated.update(requirements_approved=False, approval_source=None, plan_approval=None)
    return updated


def take_over(session, by):
    if not (by or "").strip():
        raise PolicyError("--by is required")
    event = {"at": auto_state.now(), "from": session.get("run_mode", "dev"), "to": "dev", "by": by}
    return {**session, "run_mode": "dev", "assignee": by, "code_owner": by, "commit_policy": "no_commit",
            "commit_policy_source": "default", "run_history": [*(session.get("run_history") or []), event]}


def session_holds(session, policy, branch):
    holds = []
    if session.get("run_mode") != "auto":
        holds.append("task_is_not_autonomous")
    if session.get("workflow_mode") != "fast":
        holds.append("only_fast_tasks_are_pushed")
    if session.get("branch") != branch or not auto_policy.is_work_branch(policy, branch):
        holds.append("not_the_task_work_branch")
    if not JIRA_APPROVAL.fullmatch(str(session.get("approval_source"))):
        holds.append("jira_acceptance_criteria_required")
    if open_question(session):
        holds.append("question_open")
    rounds = session.get("failed_fix_rounds") or {}
    if not isinstance(rounds, dict) or any(type(n) is not int or n >= FIX_LIMIT for n in rounds.values()):
        holds.append("fix_limit_reached")
    if session.get("fix_round_limit") is not None:
        holds.append("raised_fix_limit_needs_a_dev")
    return holds


def evidence_holds(repo, session, changed):
    review = delivery.inspect(None, session, repo)
    holds = list(review.get("handoff_holds", []))
    holds += [f"check_not_passing:{row['check']}" for row in review["checks"] if row["status"] != "PASS"]
    checks = session.get("fast_checks")
    inputs = [Path(x) for c in checks.values() for x in c["inputs"]] if isinstance(checks, dict) else []
    for path in changed:
        if "/src/" in "/" + path and not any(Path(path) == i or i in Path(path).parents for i in inputs):
            holds.append("changed_file_not_covered_by_a_check:" + path)
    return holds


def guard(repo, remote, policy, task, base):
    if policy is None or not policy["enabled"]:
        return None, ["autonomous_mode_disabled"]
    session = auto_state.read_session(repo, task)
    branch, head = auto_state.current_branch(repo), text(repo, "rev-parse", "HEAD")
    base_ref = f"refs/remotes/{remote}/{base}"
    holds = session_holds(session, policy, branch)
    if run_mode(policy, os.environ) != "auto":
        holds.append("environment_is_not_autonomous")
    if branch == base:
        holds.append("base_branch")
    if auto_state.dirty(repo):
        holds.append("uncommitted_changes")
    if fast_session.is_fast(session):
        changed = [path for path, _ in auto_policy.changes(repo, base_ref, head)]
        holds += evidence_holds(repo, session, changed)
    holds += auto_policy.diff_holds(repo, policy, base_ref, head, f"docs/ai/tasks/{task}/")
    published = auto_state.remote_state(repo, remote, policy, task)
    state = auto_state.local_state(repo, task)
    if state != published:
        holds.append("state_moved_elsewhere")
    elif not auto_state.is_saved(repo, task, state):
        holds.append("state_not_saved")
    return head, list(dict.fromkeys(holds))


def push(repo, remote, policy, task, base):
    head, holds = guard(repo, remote, policy, task, base)
    if holds:
        return {"pushed": False, "holds": holds}
    branch = auto_state.current_branch(repo)
    git(repo, "push", "--quiet", "--no-follow-tags", remote, f"{head}:refs/heads/{branch}")
    return {"pushed": True, "holds": [], "branch": branch, "head": head,
            "next": "open the PR as a draft; a human reviews, marks it ready and merges"}


def execute(args):
    repo = Path(text(args.repo, "rev-parse", "--show-toplevel")).resolve()
    if args.remote.startswith("-") or args.base.startswith("-"):
        raise PolicyError("invalid remote or base")
    git(repo, "fetch", "--quiet", "--no-tags", args.remote,
        f"+refs/heads/{args.base}:refs/remotes/{args.remote}/{args.base}")
    policy = auto_policy.load(repo, f"refs/remotes/{args.remote}/{args.base}")
    if args.action == "mode":
        return {"run_mode": run_mode(policy, os.environ)}
    if not args.task:
        raise PolicyError("--task is required")
    auto_state.task_dir(args.task)
    if os.environ.get("AAO_RUN_MODE") == "auto" and args.action not in ("restore", "guard", "push"):
        if args.action == "take-over":
            raise PolicyError("only a Dev takes over, on the Dev's own machine")
        if auto_state.read_session(repo, args.task).get("run_mode") != "auto":
            raise PolicyError("a Dev owns this task now; stop the autonomous run")
    where = (repo, args.remote, policy, args.task, args.base)
    if args.action in ("save", "restore", "guard", "push"):
        if policy is None:
            raise PolicyError(f"{auto_policy.POLICY_PATH} is not on the base branch")
        if args.action == "guard":
            holds = guard(*where)[1]
            return {"allowed": not holds, "holds": holds}
        return {"save": auto_state.save, "restore": auto_state.restore, "push": push}[args.action](*where)
    session = auto_state.read_session(repo, args.task)
    if args.action == "ask":
        updated = ask(session, args.kind, args.text)
    elif args.action == "sent":
        updated = sent(session, args.ref)
    elif args.action == "answer":
        updated = answer(session, policy, args.question, args.by, args.text, args.ref, args.changes_scope)
    else:
        updated = take_over(session, args.by)
    auto_state.write_session(repo, args.task, updated)
    return {"run_mode": updated.get("run_mode", "dev"), "stage_status": updated.get("stage_status"),
            "open_question": open_question(updated), "next": "run save so the change is not lost"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("mode", "save", "restore", "ask", "sent", "answer",
                                           "take-over", "guard", "push"))
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--task")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--base", default="main")
    parser.add_argument("--kind", choices=KINDS, default="clarification")
    parser.add_argument("--text", default="")
    parser.add_argument("--ref")
    parser.add_argument("--question", help="id of the question this reply answers, e.g. Q1")
    parser.add_argument("--by")
    parser.add_argument("--changes-scope", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = execute(args)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"error": str(exc) or type(exc).__name__}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get("holds") else 0


if __name__ == "__main__":
    sys.exit(main())
