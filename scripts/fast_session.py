"""Read-only view of a FAST session as one reviewable task (no plan file)."""
from __future__ import annotations

from pathlib import Path
import re

import task_graph


def stage_numbers():
    """Use the canonical table, including stage suffixes, without duplicating it."""
    path = Path(__file__).resolve().parents[1] / "refs/stage-contracts.md"
    text = path.read_text(encoding="utf-8")
    rows = re.findall(r"^\|\s*\d+\s*\|\s*`([^`]+)`\s*\|\s*(-?\d+(?:\.\d+)?)\s*\|", text, re.M)
    if not rows or len({name for name, _ in rows}) != len(rows):
        raise ValueError("canonical stage table is missing or invalid")
    return {name: float(number) for name, number in rows}


FAST_MODES = ("fast", "micro")  # legacy `micro` sessions are read as `fast` (ADR-0001)
DEFAULT_AC = "session.json requirements"


def is_fast(session):
    return isinstance(session, dict) and session.get("workflow_mode") in FAST_MODES


def ac_label(session, check):
    """The AC a FAST check covers; `ac` is optional in `fast_checks`."""
    return session["fast_checks"][check].get("ac") or DEFAULT_AC


def implementation_complete(session, stages):
    """Only a canonical stage number counts; NaN or an unknown number does not."""
    reached, coding = session.get("stage_reached"), stages["4_implementation"]
    if type(reached) not in (int, float) or reached not in stages.values():
        return False
    return reached > coding or (reached == coding and session.get("stage_status") == "complete")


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
        if "ac" in check and not task_graph.nonempty(check["ac"]):
            raise ValueError(f"fast_checks.{name}: ac must be a nonempty string")
        bindings[name] = {k: v for k, v in check.items() if k not in ("record", "ac")}
        if record is not None:
            records[name] = record
    task_id = session.get("task_id")
    if not task_graph.nonempty(task_id):
        raise ValueError("task_id is required to review fast_checks")
    plan = {"schema": task_graph.SCHEMA, "tasks": [
        {"id": task_id, "ac": DEFAULT_AC, "blocked_by": [],
         "checks": list(checks), "verification": bindings}]}
    task_graph.validate(plan)
    done = implementation_complete(session, stages)
    coding = session.get("stage_reached") == stages["4_implementation"]
    entry = {"status": "complete" if done else "in_progress" if coding else "pending",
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
