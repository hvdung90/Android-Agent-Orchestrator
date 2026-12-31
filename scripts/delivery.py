#!/usr/bin/env python3
"""Read-only evidence review for task advice and a local PR/QC draft."""
from __future__ import annotations

import argparse
import copy
import html
import json
from pathlib import Path
import re
import sys

import evidence
import task_graph


def inspect(plan, session, repo):
    # Validate session with the same contract before consulting external records.
    original = task_graph.advise(plan, session)
    result = {"schema": "aao-delivery-review/1", "advisory_only": True,
              "merge_ready": False, "verified_completed_tasks": [], "checks": [],
              "advice": original, "independent_review": session.get("independent_review") if isinstance(session, dict) else None}
    if plan is None:
        return result
    if any(x in original["hold_reasons"] for x in
           ("graph_session_required", "plan_changed_reconcile_approval_and_progress")):
        for task in plan["tasks"]:
            for check in task["checks"]:
                result["checks"].append({"task": task["id"], "ac": task["ac"], "check": check,
                    "declared_status": "unreconciled", "record": None,
                    "binding": task.get("verification", {}).get(check), "source_revision": None,
                    "reports": [], "log": None, "attachments": [], "status": "NOT_RUN", "freshness": "unverified",
                    "reasons": ["plan_progress_binding_unavailable"]})
        return result
    effective = copy.deepcopy(session)
    state = effective.get("task_graph")
    progress = state.get("tasks", {}) if isinstance(state, dict) else {}
    invalid = []
    for task in plan["tasks"]:
        task_id = task["id"]
        entry = progress.get(task_id, {})
        records = entry.get("check_records", {})
        if not isinstance(records, dict) or set(records) - set(task["checks"]):
            raise task_graph.GraphError(f"{task_id}: check_records must map known check IDs")
        all_pass = True
        for check in task["checks"]:
            binding = task.get("verification", {}).get(check)
            record = records.get(check)
            row = {"task": task_id, "ac": task["ac"], "check": check,
                   "declared_status": entry.get("status", "pending"), "record": record if isinstance(record, str) else None,
                   "binding": binding, "source_revision": None, "reports": [], "log": None, "attachments": [],
                   "status": "NOT_RUN", "freshness": "unverified",
                   "reasons": []}
            if binding is None:
                row["reasons"] = ["planned_verification_missing"]
            elif record is None:
                row["reasons"] = ["evidence_record_missing"]
            elif not task_graph.nonempty(record):
                row.update(status="BLOCKED", reasons=["invalid_evidence_record_path"])
            else:
                try:
                    check_result = evidence.verify(repo, record, binding["expected"],
                                                   binding["module"], binding["variant"], binding["inputs"])
                    row.update({k: check_result[k] for k in ("status", "freshness", "reasons")})
                    row.update({k: check_result[k] for k in ("source_revision", "reports", "log", "attachments")})
                except (OSError, ValueError):
                    # Record data and filesystem errors are visible gaps, never PASS.
                    row.update(status="BLOCKED", reasons=["record_unreadable_or_invalid"])
            all_pass = all_pass and row["status"] == "PASS"
            result["checks"].append(row)
        if entry.get("status") == "complete":
            if all_pass:
                result["verified_completed_tasks"].append(task_id)
            else:
                invalid.append(task_id)
                entry["status"] = "pending"
    advice = task_graph.advise(plan, effective)
    recheck = set(advice["recheck_required"]) | set(invalid)
    advice["recheck_required"] = [t["id"] for t in plan["tasks"] if t["id"] in recheck]
    result["verified_completed_tasks"] = [x for x in result["verified_completed_tasks"] if x not in recheck]
    if recheck:
        advice["decision"] = "hold"
        advice["suggested_task"] = None
        advice["hold_reasons"].append("completed_tasks_need_evidence_review")
    advice["verification_mode"] = "local_junit"
    advice["verified_completed_tasks"] = result["verified_completed_tasks"]
    # Deliberately retain evidence_verified=false. These are scoped local checks.
    result["advice"] = advice
    return result


def cell(value):
    text = str(value)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"([\\`*_\[\]#!])", r"\\\1", text)
    return html.escape(text, quote=True).replace("|", "&#124;")


def render(review):
    lines = ["# PR and QC handoff draft", "",
             "Local JUnit evidence review. Approval, manual checks and Gate F/G remain to be reviewed.", "",
             "| AC | Task and check | Current result | Source revision | Module / variant | Expected tests | Inputs | Record and artifacts | Remaining action |",
             "|---|---|---|---|---|---|---|---|---|"]
    for row in review["checks"]:
        b = row["binding"] or {}
        remaining = ", ".join(row["reasons"]) or "Confirm AC coverage and remaining checks"
        artifacts = [row["record"], *row["reports"], row["log"], *row["attachments"]]
        values = [row["ac"], row["task"] + " / " + row["check"], row["status"], row["source_revision"] or "not verified",
                  b.get("module", "unbound") + " / " + b.get("variant", "unbound"),
                  ", ".join(b.get("expected", [])), ", ".join(b.get("inputs", [])),
                  ", ".join(x for x in artifacts if x) or "not recorded", remaining]
        lines.append("| " + " | ".join(cell(v) for v in values) + " |")
    if not review["checks"]:
        lines += ["", "No planned local evidence bindings. Follow the existing checklist and manual evidence review."]
    advice = review["advice"]
    lines += ["", "## Next task advice", "", "Decision — " + cell(advice["decision"])]
    if advice["suggested_task"]:
        lines += ["", "Suggested task — " + cell(advice["suggested_task"])]
    if advice["hold_reasons"]:
        lines += ["", "Reasons to wait — " + cell(", ".join(advice["hold_reasons"]))]
    if advice["recheck_required"]:
        lines += ["", "Recheck tasks — " + cell(", ".join(advice["recheck_required"]))]
    independent = review["independent_review"]
    status = independent.get("status", "not recorded") if isinstance(independent, dict) else "not recorded"
    lines += ["", "## Review and QC still owed", "", "Independent review — " + cell(status) + " (declared)", "",
              "- Confirm user-visible change, build ID, source revision and impact scope.",
              "- Add device/UI checks, expected behavior, priority, owner and prerequisites from the approved AC/test matrix.",
              "- Inspect actual reports and local logs. Attach redacted evidence in the approved location.",
              "- Add outstanding findings, rollback and suggested commit message where applicable.", "",
              "This draft does not establish merge readiness. Source scope, module and variant remain caller-declared."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    args = parser.parse_args(argv)
    try:
        result = inspect(task_graph.read_plan(args.plan), json.loads(args.session.read_text(encoding="utf-8")), args.repo)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.format == "json" else render(result), end="\n" if args.format == "json" else "")
    return 0  # draft generated, never a verification or merge exit code


if __name__ == "__main__":
    sys.exit(main())
