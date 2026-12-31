#!/usr/bin/env python3
"""Read-only recovery review for one explicitly selected task session."""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys

import delivery
import evidence
import task_graph


def stage_numbers():
    """Use the canonical table, including stage suffixes, without duplicating it."""
    path = Path(__file__).resolve().parents[1] / "refs/stage-contracts.md"
    text = path.read_text(encoding="utf-8")
    rows = re.findall(r"^\|\s*\d+\s*\|\s*`([^`]+)`\s*\|\s*(-?\d+(?:\.\d+)?)\s*\|", text, re.M)
    if not rows or len({name for name, _ in rows}) != len(rows):
        raise ValueError("canonical stage table is missing or invalid")
    return {name: float(number) for name, number in rows}


def git_context(repo):
    def read(*args):
        try:
            return subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
                                            "-C", str(repo), *args], stderr=subprocess.DEVNULL)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise ValueError("cannot read Git context") from exc
    head = read("rev-parse", "HEAD").decode().strip()
    branch = read("branch", "--show-current").decode().strip()
    changed = read("diff", "--no-ext-diff", "--name-only", "-z", "HEAD")
    untracked = read("ls-files", "--others", "--exclude-standard", "-z")
    return {"head": head, "branch": branch or None,
            "changed_tracked": changed.decode("utf-8", "replace").rstrip("\0").split("\0") if changed else [],
            "untracked": untracked.decode("utf-8", "replace").rstrip("\0").split("\0") if untracked else []}


FAST_MODES = ("fast", "micro")  # legacy `micro` sessions are read as `fast` (ADR-0001)


def fast_graph(session, stages):
    """Express FAST's single TDD task as a one-task graph, in memory only.

    FAST has no plan file, so the expectations come from the session's own
    `fast_checks`. Returns (None, session) when none were recorded.
    """
    checks = session.get("fast_checks")
    if checks is None:
        return None, session
    if not isinstance(checks, dict) or not checks:
        raise ValueError("fast_checks must map check IDs to bindings")
    bindings, records = {}, {}
    for name, check in checks.items():
        if not isinstance(check, dict):
            raise ValueError(f"fast_checks.{name}: expected object")
        record = check.get("record")
        if record is not None and not task_graph.nonempty(record):
            raise ValueError(f"fast_checks.{name}: record must be a path or null")
        bindings[name] = {k: v for k, v in check.items() if k != "record"}
        if record is not None:
            records[name] = record
    task_id = session.get("task_id")
    if not task_graph.nonempty(task_id):
        raise ValueError("task_id is required to review fast_checks")
    plan = {"schema": task_graph.SCHEMA, "tasks": [
        {"id": task_id, "ac": "session.json requirements", "blocked_by": [],
         "checks": list(checks), "verification": bindings}]}
    task_graph.validate(plan)
    reached, coding = session.get("stage_reached"), stages["4_implementation"]
    known = type(reached) in (int, float)
    done = known and (reached > coding or (reached == coding and session.get("stage_status") == "complete"))
    entry = {"status": "complete" if done else "in_progress" if known and reached == coding else "pending",
             "check_records": records}
    if session.get("stage_status") == "blocked":
        blocker = session.get("blocker")
        entry.update(status="blocked", reason=blocker if task_graph.nonempty(blocker) else "stage blocked")
    elif done:
        entry["evidence_refs"] = sorted(set(records.values())) or ["not recorded"]
    # Write access has no FAST field; the report always asks to check the writer.
    state = {"plan_digest": task_graph.digest(plan), "write_access": "clear", "tasks": {task_id: entry}}
    return plan, {**session, "workflow_mode": "fast", "task_graph": state}


def fast_holds(session):
    holds = []
    if session.get("fast_checks") is None:
        holds.append("fast_checks_not_recorded")
    if session.get("requirements_approved") is not True:
        holds.append("requirements_approval_required")
    if not task_graph.nonempty(session.get("approval_source")):
        holds.append("approval_source_required")
    return holds


def inspect(repo, plan, session, *, artifacts=None, candidates=None):
    repo = Path(repo).resolve()
    if not isinstance(session, dict):
        raise ValueError("session must be an object")
    stages = stage_numbers()
    fast = plan is None and session.get("workflow_mode") in FAST_MODES
    reviewed = session
    if fast:
        plan, reviewed = fast_graph(session, stages)
    task_graph.advise(plan, reviewed)
    preview = copy.deepcopy(reviewed)
    state = preview.get("task_graph")
    candidate_bindings = []
    seen = set()
    for candidate in candidates or []:
        if not isinstance(candidate, (list, tuple)) or len(candidate) != 3:
            raise ValueError("candidate needs TASK CHECK RECORD")
        task_id, check, record = candidate
        if not all(task_graph.nonempty(x) for x in candidate):
            raise ValueError("candidate TASK CHECK RECORD must be nonempty strings")
        if (plan is None or not isinstance(state, dict) or
                state.get("plan_digest") != task_graph.digest(plan)):
            raise ValueError("reconcile graph session before adding candidate pointers")
        tasks = {t["id"]: t for t in plan["tasks"]}
        if task_id not in tasks or check not in tasks[task_id]["checks"]:
            raise ValueError("candidate must name a planned task and check")
        if (task_id, check) in seen:
            raise ValueError("duplicate candidate task/check")
        seen.add((task_id, check))
        evidence.relative(repo, record)
        entry = state.setdefault("tasks", {}).setdefault(task_id, {"status": "pending"})
        records = entry.setdefault("check_records", {})
        if not isinstance(records, dict):
            raise ValueError("check_records must be an object")
        if records.get(check) is not None and records[check] != record:
            raise ValueError("candidate conflicts with an existing record pointer")
        records[check] = record
        candidate_bindings.append({"task": task_id, "check": check, "record": record})
    review = delivery.inspect(plan, preview, repo)
    git = git_context(repo)
    holds = []
    if not task_graph.nonempty(session.get("task_id")):
        holds.append("task_id_required")
    stage_id, reached = session.get("stage_id"), session.get("stage_reached")
    if stage_id is None:
        holds.append("legacy_stage_requires_review")
    elif not isinstance(stage_id, str) or stage_id not in stages:
        holds.append("unknown_stage_id")
    elif type(reached) not in (int, float) or reached != stages[stage_id]:
        holds.append("stage_id_reached_mismatch")
    if session.get("stage_status") not in ("in_progress", "complete", "blocked"):
        holds.append("stage_status_requires_review")
    elif session["stage_status"] == "blocked":
        holds.append("stage_blocked")
    if not git["branch"]:
        holds.append("detached_head_requires_review")
    elif session.get("branch") != git["branch"]:
        holds.append("branch_mismatch")
    artifact_rows = []
    for path in artifacts or []:
        target = evidence.relative(repo, path)
        exists = target.is_file()
        artifact_rows.append({"path": path, "exists": exists})
    if any(not x["exists"] for x in artifact_rows):
        holds.append("required_artifacts_missing")
    if fast:
        holds.extend(fast_holds(session))
    # A single recorded in-progress writer is the interrupted context to review.
    # It is never assumed released. Other policy holds must remain visible.
    for reason in review["advice"]["hold_reasons"]:
        if fast and reason == "fast_uses_single_task":
            continue  # expected: FAST is reviewed here, never scheduled as a graph
        if reason not in ("active_writer", "no_ready_tasks") and reason not in holds:
            holds.append(reason)
    progress = state.get("tasks", {}) if isinstance(state, dict) else {}
    if not isinstance(progress, dict):
        progress = {}
    tasks = []
    for task in plan["tasks"] if plan else []:
        rows = [x for x in review["checks"] if x["task"] == task["id"]]
        entry = progress.get(task["id"], {})
        entry = entry if isinstance(entry, dict) else {}
        declared = entry.get("status", "pending")
        passing = [x["check"] for x in rows if x["status"] == "PASS"]
        remaining = [x["check"] for x in rows if x["status"] != "PASS"]
        all_pass = bool(rows) and not remaining
        if declared == "blocked":
            action = "resolve_task_blocker"
        elif task["id"] in review["advice"]["recheck_required"]:
            action = "review_dependency_or_evidence"
        elif declared == "complete" and all_pass:
            action = "retain_declared_completion"
        elif declared == "in_progress" and all_pass:
            action = "review_completion"
        elif all_pass:
            action = "review_unrecorded_progress"
        elif any(x["freshness"] == "stale" for x in rows):
            action = "rerun_checks"
        elif any(x["status"] in ("FAIL", "BLOCKED") for x in rows):
            action = "collect_or_diagnose_evidence"
        else:
            action = "follow_fast_workflow" if fast else "follow_plan"
        tasks.append({"id": task["id"], "ac": task["ac"], "declared_status": declared,
                      "action": action, "passing_checks": passing, "remaining_checks": remaining,
                      "blocker": entry.get("reason"), "blocked_by": task["blocked_by"]})
    next_action = ("reconcile_context" if holds else "review_interrupted_task"
                   if any(t["action"] in ("review_completion", "review_unrecorded_progress") for t in tasks)
                   else "review_stage_integrity")
    return {"schema": "aao-resume-review/1", "advisory_only": True,
            "observed_at": datetime.now(timezone.utc).isoformat(), "task_id": session.get("task_id"),
            "stage_id": stage_id, "stage_reached": reached, "stage_status": session.get("stage_status"),
            "declared_branch": session.get("branch"), "code_owner": session.get("code_owner"),
            "workflow_mode": session.get("workflow_mode"), "approval_source": session.get("approval_source"),
            "assignee": session.get("assignee"), "session_blocker": session.get("blocker"),
            "declared_resume_entry_point": session.get("resume_entry_point"),
            "git": git, "artifacts": artifact_rows, "full_stage_integrity_verified": False,
            "candidate_bindings": candidate_bindings, "tasks": tasks, "checks": review["checks"],
            "advice": review["advice"], "reconciliation_holds": holds,
            "next_action": next_action, "session_modified": False}


def render(result):
    cell = delivery.cell
    lines = ["# Resume and handoff review", "", "Task — " + cell(result["task_id"] or "not recorded"),
             "", "Observed — " + cell(result["observed_at"]), "",
             "Stage — " + cell(result["stage_id"] or "legacy") + " / " + cell(result["stage_status"]),
             "", "HEAD — " + cell(result["git"]["head"]), "",
             "Branch — " + cell(result["git"]["branch"] or "detached"), "",
             "Recorded branch — " + cell(result["declared_branch"] or "not recorded"), "",
             "Recorded code owner — " + cell(result["code_owner"] or "not recorded"), "",
             "Recorded assignee — " + cell(result["assignee"] or "not recorded"), "",
             "Recorded approval source — " + cell(result["approval_source"] or "not recorded"), "",
             "Session blocker — " + cell(result["session_blocker"] or "none recorded"), "",
             "Next review action — " + cell(result["next_action"]), "",
             "This is a partial check. The full stage integrity review in refs/stage-contracts.md is still required.", "",
             "| Task / AC | Declared state | Action to review | Passing local checks | Checks still owed |",
             "|---|---|---|---|---|"]
    for task in result["tasks"]:
        values = [task["id"] + " / " + task["ac"], task["declared_status"], task["action"],
                  ", ".join(task["passing_checks"]) or "none", ", ".join(task["remaining_checks"]) or "none"]
        lines.append("| " + " | ".join(cell(v) for v in values) + " |")
    for task in result["tasks"]:
        if task["blocker"]:
            lines.append("\nTask " + cell(task["id"]) + " blocker — " + cell(task["blocker"]) + "\n")
    lines += ["", "## Context to reconcile", ""]
    for reason in result["reconciliation_holds"]:
        lines.append("- " + cell(reason))
    if not result["reconciliation_holds"]:
        lines.append("No additional holds found within this partial check.")
    lines += ["", "Recorded resume entry — " + cell(result["declared_resume_entry_point"] or "not recorded"), "",
              "Changed tracked paths — " + cell(", ".join(result["git"]["changed_tracked"]) or "none"), "",
              "Untracked paths — " + cell(", ".join(result["git"]["untracked"]) or "none"), ""]
    for item in result["artifacts"]:
        lines.append("- Artifact " + cell(item["path"]) + (" exists" if item["exists"] else " is missing"))
    lines += ["", "## Evidence pointers", "", "| Task / check | Result | Record | Reason |", "|---|---|---|---|"]
    for row in result["checks"]:
        values = [row["task"] + " / " + row["check"], row["status"], row["record"] or "not recorded", ", ".join(row["reasons"]) or "scoped local pass"]
        lines.append("| " + " | ".join(cell(v) for v in values) + " |")
    if result["candidate_bindings"]:
        lines += ["", "Candidate pointers are preview-only and have not been written into the session."]
    lines += ["", "Check whether the recorded writer is still active, inspect partial code and verify required stage outputs before resuming.",
              "Passing tests do not by themselves establish implementation completion. No task, stage, lock or approval was updated."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--plan", type=Path, help="implementation plan; omit only for a fast session")
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--artifact", action="append", default=[])
    parser.add_argument("--candidate", nargs=3, action="append", metavar=("TASK", "CHECK", "RECORD"), default=[])
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    args = parser.parse_args(argv)
    try:
        session = json.loads(args.session.read_text(encoding="utf-8"))
        if args.plan is None and not (isinstance(session, dict) and session.get("workflow_mode") in FAST_MODES):
            raise ValueError("--plan is required unless the session workflow_mode is fast")
        result = inspect(args.repo, task_graph.read_plan(args.plan) if args.plan else None, session,
                         artifacts=args.artifact, candidates=args.candidate)
        output = (json.dumps(result, ensure_ascii=False, indent=2) + "\n" if args.format == "json"
                  else render(result))
        output.encode("utf-8")  # lone surrogates in session text are bad input, not a crash
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(output, end="")
    return 0  # a review report was produced, never permission to resume


if __name__ == "__main__":
    sys.exit(main())
