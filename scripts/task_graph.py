#!/usr/bin/env python3
"""Read-only task advice, with optional planned local JUnit evidence review."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

SCHEMA = "aao-task-graph/1"
DEFAULT_FIX_ROUNDS = 2  # team workflow: same failure, at most two failed fixes, then the Dev decides


class GraphError(ValueError):
    pass


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def strings(value, name, *, required=False):
    if not isinstance(value, list) or (required and not value):
        raise GraphError(f"{name}: expected {'nonempty ' if required else ''}list")
    if not all(nonempty(x) for x in value) or len(set(value)) != len(value):
        raise GraphError(f"{name}: expected unique nonempty strings")


def validate(plan):
    if not isinstance(plan, dict) or plan.get("schema") != SCHEMA:
        raise GraphError(f"explicit graph requires schema {SCHEMA}")
    tasks = plan.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise GraphError("tasks: expected nonempty list")
    ids = set()
    for task in tasks:
        if not isinstance(task, dict) or not nonempty(task.get("id")):
            raise GraphError("task requires a nonempty id")
        name = task["id"]
        if name in ids:
            raise GraphError(f"duplicate id {name}")
        ids.add(name)
        if not nonempty(task.get("ac")):
            raise GraphError(f"{name}: ac required")
        strings(task.get("blocked_by"), f"{name}.blocked_by")
        strings(task.get("checks"), f"{name}.checks", required=True)
        if "verification" in task:
            bindings = task["verification"]
            if not isinstance(bindings, dict) or set(bindings) - set(task["checks"]):
                raise GraphError(f"{name}: verification must map known check IDs")
            for check, binding in bindings.items():
                if not isinstance(binding, dict) or not all(nonempty(binding.get(k)) for k in ("module", "variant")):
                    raise GraphError(f"{name}.{check}: module and variant required")
                strings(binding.get("expected"), f"{name}.{check}.expected", required=True)
                strings(binding.get("inputs"), f"{name}.{check}.inputs", required=True)
                if any("#" not in x for x in binding["expected"]):
                    raise GraphError(f"{name}.{check}: exact Class#test IDs required")
    edges = {t["id"]: t["blocked_by"] for t in tasks}
    for name, blockers in edges.items():
        for blocker in blockers:
            if blocker not in ids:
                raise GraphError(f"{name}: unknown blocker {blocker}")
    # Iterative DFS keeps large or adversarial input from exhausting recursion.
    done = set()
    for root in edges:
        trail, visiting = [], set()
        stack = [(root, False)]
        while stack:
            name, leaving = stack.pop()
            if leaving:
                visiting.remove(name)
                trail.pop()
                done.add(name)
            elif name in visiting:
                start = trail.index(name)
                raise GraphError("cycle: " + " -> ".join(trail[start:] + [name]))
            elif name not in done:
                visiting.add(name)
                trail.append(name)
                stack.append((name, True))
                stack.extend((x, False) for x in reversed(edges[name]))
    return tasks


def digest(plan):
    """Binds progress to the complete graph, including order and check names."""
    validate(plan)
    return hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode("utf-8")).hexdigest()


def read_plan(path):
    text = Path(path).read_text(encoding="utf-8")
    if Path(path).suffix == ".json":
        try:
            result = json.loads(text)
        except ValueError as exc:
            raise GraphError("invalid plan JSON") from exc
    else:
        starts = re.findall(r"^```aao-task-graph\s*$", text, re.M)
        if not starts:
            return None
        blocks = re.findall(r"^```aao-task-graph\s*\n(.*?)^```\s*$", text, re.M | re.S)
        if len(starts) != 1 or len(blocks) != 1:
            raise GraphError("expected one closed aao-task-graph block")
        try:
            result = json.loads(blocks[0])
        except ValueError as exc:
            raise GraphError("invalid task graph JSON") from exc
    validate(result)
    return result


def fix_limit(session):
    """Rounds allowed per symptom, and whether a raise lacks a human decision."""
    limit = session.get("fix_round_limit")
    limit = DEFAULT_FIX_ROUNDS if limit is None else limit
    if type(limit) is not int or limit < 1:
        raise GraphError("fix_round_limit: expected positive integer")
    source = session.get("fix_round_limit_source")
    human = isinstance(source, str) and source.startswith("human:") and bool(source[len("human:"):].strip())
    if limit > DEFAULT_FIX_ROUNDS and not human:
        return DEFAULT_FIX_ROUNDS, True
    return limit, False


def fix_holds(session):
    limit, unsourced = fix_limit(session)
    rounds = session.get("failed_fix_rounds")
    rounds = {} if rounds is None else rounds
    if not isinstance(rounds, dict) or not all(
            nonempty(k) and type(v) is int and v >= 0 for k, v in rounds.items()):
        raise GraphError("failed_fix_rounds: expected symptom names mapped to nonnegative integers")
    holds = ["fix_round_limit_source_required"] if unsourced else []
    if any(v >= limit for v in rounds.values()):
        holds.append("fix_limit_reached")
    return holds


def advise(plan, session):
    result = {"schema": "aao-task-advice/1", "advisory_only": True,
              "evidence_verified": False, "decision": "hold", "suggested_task": None,
              "ready": [], "active": [], "waiting": {}, "recheck_required": [],
              "hold_reasons": []}
    if isinstance(session, dict):
        result["hold_reasons"].extend(fix_holds(session))
    if plan is None:
        result["decision"] = "legacy_checklist"
        return result
    tasks = validate(plan)
    result["plan_digest"] = digest(plan)
    if not isinstance(session, dict):
        raise GraphError("session: expected object")
    holds = result["hold_reasons"]
    mode = session.get("workflow_mode")
    if mode == "fast":
        holds.append("fast_uses_single_task")
    elif mode not in ("standard", "governed"):
        holds.append("workflow_mode_required")
    if session.get("requirements_approved") is not True:
        holds.append("requirements_approval_required")
    for field in ("code_owner", "branch"):
        if not nonempty(session.get(field)):
            holds.append(field + "_required")
    if session.get("blocker"):
        holds.append("session_blocked")
    if mode in ("standard", "governed"):
        approval = session.get("plan_approval")
        if not isinstance(approval, dict) or not all(nonempty(approval.get(k)) for k in
                                                    ("approver", "approved_at", "ref")):
            holds.append("plan_approval_required")
    state = session.get("task_graph")
    if not isinstance(state, dict):
        holds.append("graph_session_required")
        return result
    if state.get("plan_digest") != result["plan_digest"]:
        holds.append("plan_changed_reconcile_approval_and_progress")
        return result
    if state.get("write_access") != "clear":
        holds.append("write_access_not_clear")
    if "budget_exhausted" in state and not isinstance(state["budget_exhausted"], bool):
        raise GraphError("budget_exhausted: expected boolean")
    if state.get("budget_exhausted") is True:
        holds.append("budget_exhausted")
    limit = state.get("retry_limit")
    if limit is not None and (type(limit) is not int or limit < 1):
        raise GraphError("retry_limit: expected positive integer")
    # The graph may only tighten the limit; raising it needs a human decision.
    allowed = fix_limit(session)[0]
    limit = allowed if limit is None else min(limit, allowed)
    if "fix_limit_reached" not in holds and any(
            v >= limit for v in (session.get("failed_fix_rounds") or {}).values()):
        holds.append("fix_limit_reached")
    progress = state.get("tasks", {})
    ids = {t["id"] for t in tasks}
    if not isinstance(progress, dict) or set(progress) - ids:
        raise GraphError("session tasks: unknown ids or invalid object")
    for name, item in progress.items():
        if not isinstance(item, dict) or item.get("status") not in (
                "pending", "in_progress", "complete", "blocked"):
            raise GraphError(f"{name}: invalid status")
        if item["status"] == "complete":
            strings(item.get("evidence_refs"), f"{name}.evidence_refs", required=True)
        if item["status"] == "blocked" and not nonempty(item.get("reason")):
            raise GraphError(f"{name}: blocked requires reason")
        rounds = item.get("failed_fix_rounds", 0)
        if type(rounds) is not int or rounds < 0:
            raise GraphError(f"{name}: failed_fix_rounds requires nonnegative integer")
    # A reopened predecessor invalidates descendants, including declared completions.
    complete = {n for n, v in progress.items() if v["status"] == "complete"}
    effective = set()
    while True:
        newer = effective | {t["id"] for t in tasks if t["id"] in complete
                              and set(t["blocked_by"]) <= effective}
        if newer == effective:
            break
        effective = newer
    result["recheck_required"] = [t["id"] for t in tasks if t["id"] in complete - effective]
    for task in tasks:
        name = task["id"]
        item = progress.get(name, {"status": "pending"})
        if item["status"] == "in_progress":
            result["active"].append(name)
        if name in effective:
            continue
        reasons = ["dependency:" + x for x in task["blocked_by"] if x not in effective]
        if item["status"] == "blocked":
            reasons.append("task_blocked")
        if item.get("failed_fix_rounds", 0) >= limit:
            reasons.append("retry_limit_reached")
            if item["status"] == "in_progress" and "fix_limit_reached" not in holds:
                holds.append("fix_limit_reached")
        if reasons:
            result["waiting"][name] = reasons
        elif item["status"] != "in_progress":
            result["ready"].append(name)
    if result["active"]:
        holds.append("active_writer" if len(result["active"]) == 1 else "multiple_active_writers")
    if holds:
        return result
    if result["ready"]:
        result["decision"] = "suggest"
        result["suggested_task"] = result["ready"][0]
    elif len(effective) == len(tasks):
        result["decision"] = "declared_complete_review_evidence"
    else:
        holds.append("no_ready_tasks")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--session", type=Path)
    parser.add_argument("--repo", type=Path, help="opt into local JUnit evidence review")
    parser.add_argument("--validate", action="store_true", help="validate graph and print digest only")
    args = parser.parse_args(argv)
    try:
        plan = read_plan(args.plan)
        if args.validate:
            result = {"schema": SCHEMA, "plan_digest": digest(plan)} if plan else {"decision": "legacy_checklist"}
        else:
            state = json.loads(args.session.read_text(encoding="utf-8")) if args.session else {}
            if args.repo:
                from delivery import inspect
                result = inspect(plan, state, args.repo)["advice"]
            else:
                result = advise(plan, state)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0  # advisory hold is a valid report, never permission to execute


if __name__ == "__main__":
    sys.exit(main())
