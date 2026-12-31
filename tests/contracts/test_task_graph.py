"""Behavior tests for the read-only task graph advisor."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import task_graph as graph


def plan():
    return {"schema": "aao-task-graph/1", "tasks": [
        {"id": "A", "ac": "AC-01", "blocked_by": [], "checks": ["search"]},
        {"id": "B", "ac": "AC-02", "blocked_by": ["A"], "checks": ["empty"]},
        {"id": "C", "ac": "AC-03", "blocked_by": ["A"], "checks": ["back"]},
    ]}


def session(p):
    return {"workflow_mode": "standard", "requirements_approved": True,
            "code_owner": "dev", "branch": "feature/search", "blocker": None,
            "plan_approval": {"approver": "dev", "approved_at": "2026-12-31", "ref": "jira:42"},
            "task_graph": {"plan_digest": graph.digest(p), "tasks": {},
                           "write_access": "clear"}}


class GraphTests(unittest.TestCase):
    def test_frontier_and_one_suggestion(self):
        p = plan()
        s = session(p)
        self.assertEqual(graph.advise(p, s)["suggested_task"], "A")
        s["task_graph"]["tasks"]["A"] = {"status": "complete", "evidence_refs": ["red.txt", "green.txt"]}
        r = graph.advise(p, s)
        self.assertEqual(r["ready"], ["B", "C"])
        self.assertEqual(r["suggested_task"], "B")
        self.assertFalse(r["evidence_verified"])

    def test_duplicate_unknown_self_and_cycle(self):
        for mutate, error in [
            (lambda p: p["tasks"].append(copy.deepcopy(p["tasks"][0])), "duplicate"),
            (lambda p: p["tasks"][2]["blocked_by"].append("Z"), "C.*Z"),
            (lambda p: p["tasks"][0]["blocked_by"].append("A"), "A.*A"),
            (lambda p: p["tasks"][0]["blocked_by"].append("B"), "A -> B -> A"),
        ]:
            with self.subTest(error=error):
                p = plan()
                mutate(p)
                with self.assertRaisesRegex(graph.GraphError, error):
                    graph.validate(p)

    def test_missing_blocked_by_is_not_independence(self):
        p = plan()
        del p["tasks"][0]["blocked_by"]
        with self.assertRaisesRegex(graph.GraphError, "blocked_by"):
            graph.validate(p)

    def test_reopened_parent_invalidates_descendants(self):
        p = plan()
        s = session(p)
        for name in ("B", "C"):
            s["task_graph"]["tasks"][name] = {"status": "complete", "evidence_refs": ["log"]}
        r = graph.advise(p, s)
        self.assertEqual(r["ready"], ["A"])
        self.assertEqual(set(r["recheck_required"]), {"B", "C"})

    def test_complete_without_evidence_is_rejected(self):
        p = plan()
        s = session(p)
        s["task_graph"]["tasks"]["A"] = {"status": "complete"}
        with self.assertRaisesRegex(graph.GraphError, "evidence_refs"):
            graph.advise(p, s)

    def test_all_done_still_requires_evidence_review(self):
        p = plan()
        s = session(p)
        s["task_graph"]["tasks"] = {t["id"]: {"status": "complete", "evidence_refs": ["log"]}
                                         for t in p["tasks"]}
        r = graph.advise(p, s)
        self.assertEqual(r["decision"], "declared_complete_review_evidence")
        self.assertIsNone(r["suggested_task"])
        self.assertFalse(r["evidence_verified"])

    def test_multiple_active_writers_hold(self):
        p = plan()
        s = session(p)
        s["task_graph"]["tasks"] = {n: {"status": "in_progress"} for n in ("B", "C")}
        self.assertIn("multiple_active_writers", graph.advise(p, s)["hold_reasons"])

    def test_invalid_shape_and_counter_types(self):
        for value in ([], {}, {"schema": "unknown"}, {"schema": graph.SCHEMA, "tasks": []}):
            with self.subTest(value=value), self.assertRaises(graph.GraphError):
                graph.validate(value)
        p = plan()
        for field, value in (("retry_limit", True), ("retry_limit", 0), ("budget_exhausted", "false")):
            s = session(p)
            s["task_graph"][field] = value
            with self.assertRaises(graph.GraphError):
                graph.advise(p, s)
        for value in (True, -1, "2"):
            s = session(p)
            s["task_graph"]["tasks"]["A"] = {"status": "pending", "failed_fix_rounds": value}
            with self.assertRaises(graph.GraphError):
                graph.advise(p, s)

    def test_transitive_reopen(self):
        p = plan()
        p["tasks"][2]["blocked_by"] = ["B"]
        s = session(p)
        s["task_graph"]["tasks"] = {n: {"status": "complete", "evidence_refs": ["log"]}
                                         for n in ("B", "C")}
        self.assertEqual(graph.advise(p, s)["recheck_required"], ["B", "C"])

    def test_plan_approval_in_standard_and_governed(self):
        p = plan()
        for mode in ("standard", "governed"):
            with self.subTest(mode=mode):
                s = session(p)
                s["workflow_mode"] = mode
                self.assertEqual(graph.advise(p, s)["suggested_task"], "A")
                s["plan_approval"]["ref"] = ""
                self.assertIn("plan_approval_required", graph.advise(p, s)["hold_reasons"])
                del s["plan_approval"]
                self.assertIn("plan_approval_required", graph.advise(p, s)["hold_reasons"])

    def test_missing_owner_approval_lock_or_blocker_holds(self):
        for key, value, reason in [("requirements_approved", False, "requirements_approval_required"),
                                   ("code_owner", None, "code_owner_required"),
                                   ("branch", None, "branch_required"),
                                   ("blocker", "environment", "session_blocked")]:
            p = plan()
            s = session(p)
            s[key] = value
            r = graph.advise(p, s)
            self.assertIsNone(r["suggested_task"])
            self.assertIn(reason, r["hold_reasons"])
        p = plan()
        s = session(p)
        del s["task_graph"]["write_access"]
        self.assertIn("write_access_not_clear", graph.advise(p, s)["hold_reasons"])

    def test_active_writer_prevents_second_suggestion(self):
        p = plan()
        s = session(p)
        s["task_graph"]["tasks"]["A"] = {"status": "in_progress"}
        r = graph.advise(p, s)
        self.assertIsNone(r["suggested_task"])
        self.assertEqual(r["active"], ["A"])

    def test_stale_plan_does_not_reuse_approval_or_completion(self):
        p = plan()
        s = session(p)
        p["tasks"][0]["checks"].append("another")
        r = graph.advise(p, s)
        self.assertIn("plan_changed_reconcile_approval_and_progress", r["hold_reasons"])
        self.assertIsNone(r["suggested_task"])

    def test_bad_states_fail_with_useful_error(self):
        p = plan()
        for states in [{"Z": {"status": "pending"}}, {"A": {"status": "PASS"}},
                       {"A": {"status": "blocked"}}, {"A": []}]:
            s = session(p)
            s["task_graph"]["tasks"] = states
            with self.assertRaises(graph.GraphError):
                graph.advise(p, s)

    def test_blocked_part_allows_unrelated_work(self):
        p = plan()
        s = session(p)
        s["task_graph"]["tasks"] = {
            "A": {"status": "complete", "evidence_refs": ["log"]},
            "B": {"status": "blocked", "reason": "copy awaiting PIC"}}
        self.assertEqual(graph.advise(p, s)["suggested_task"], "C")

    def test_optional_retry_limit_and_budget(self):
        p = plan()
        s = session(p)
        s["task_graph"]["tasks"]["A"] = {"status": "pending", "failed_fix_rounds": 2}
        self.assertEqual(graph.advise(p, s)["waiting"]["A"], ["retry_limit_reached"])
        s["task_graph"]["tasks"]["A"]["failed_fix_rounds"] = 1
        self.assertEqual(graph.advise(p, s)["suggested_task"], "A")
        s["task_graph"]["retry_limit"] = 1
        self.assertIsNone(graph.advise(p, s)["suggested_task"])
        s["task_graph"]["budget_exhausted"] = True
        self.assertIn("budget_exhausted", graph.advise(p, s)["hold_reasons"])

    def test_active_task_at_the_limit_is_a_visible_hold(self):
        p = plan()
        s = session(p)
        s["task_graph"]["tasks"]["A"] = {"status": "in_progress", "failed_fix_rounds": 2}
        self.assertIn("fix_limit_reached", graph.advise(p, s)["hold_reasons"])
        s["task_graph"]["tasks"]["A"].update(status="complete", evidence_refs=["log"])
        self.assertNotIn("fix_limit_reached", graph.advise(p, s)["hold_reasons"])

    def test_only_a_recorded_human_decision_raises_the_limit(self):
        p = plan()
        s = session(p)
        s["task_graph"]["tasks"]["A"] = {"status": "pending", "failed_fix_rounds": 2}
        s["task_graph"]["retry_limit"] = 9
        self.assertIsNone(graph.advise(p, s)["suggested_task"])
        s["fix_round_limit"] = 3
        for source in (None, "default", "human:", "human:   ", "agent: ok"):
            s["fix_round_limit_source"] = source
            r = graph.advise(p, s)
            self.assertIn("fix_round_limit_source_required", r["hold_reasons"])
            self.assertEqual(r["waiting"]["A"], ["retry_limit_reached"])
        s["fix_round_limit_source"] = "human: try the repository layer instead"
        self.assertEqual(graph.advise(p, s)["suggested_task"], "A")

    def test_session_symptom_counts_hold_and_are_validated(self):
        p = plan()
        s = session(p)
        s["failed_fix_rounds"] = {"npe-on-back": 1, "empty-list": 1}
        self.assertEqual(graph.advise(p, s)["suggested_task"], "A")
        s["failed_fix_rounds"]["empty-list"] = 2
        self.assertIn("fix_limit_reached", graph.advise(p, s)["hold_reasons"])
        for field, bad in (("failed_fix_rounds", []), ("failed_fix_rounds", {"x": -1}), ("failed_fix_rounds", {"x": True}),
                           ("failed_fix_rounds", {" ": 1}), ("fix_round_limit", 0), ("fix_round_limit", True)):
            with self.subTest(field=field, bad=bad), self.assertRaises(graph.GraphError):
                graph.advise(p, {**session(p), field: bad})

    def test_retry_limit_also_tightens_symptom_counts(self):
        p = plan()
        s = session(p)
        s["failed_fix_rounds"] = {"crash": 1}
        self.assertEqual(graph.advise(p, s)["suggested_task"], "A")
        s["task_graph"]["retry_limit"] = 1
        r = graph.advise(p, s)
        self.assertEqual((r["suggested_task"], r["hold_reasons"]), (None, ["fix_limit_reached"]))

    def test_no_state_does_not_reconstruct_progress(self):
        p = plan()
        r = graph.advise(p, {})
        self.assertIsNone(r["suggested_task"])
        self.assertIn("graph_session_required", r["hold_reasons"])

    def test_fast_and_legacy_keep_existing_path(self):
        self.assertEqual(graph.advise(None, {})["decision"], "legacy_checklist")
        p = plan()
        s = session(p)
        s["workflow_mode"] = "fast"
        self.assertIn("fast_uses_single_task", graph.advise(p, s)["hold_reasons"])

    def test_cli_read_only_and_legacy_markdown(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            p = plan()
            (folder / "plan.md").write_text("# Plan\n```aao-task-graph\n" + json.dumps(p) + "\n```\n")
            (folder / "session.json").write_text(json.dumps(session(p)))
            before = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in folder.iterdir()}
            result = subprocess.run([sys.executable, str(ROOT / "scripts/task_graph.py"),
                                     "--plan", str(folder / "plan.md"), "--session", str(folder / "session.json")],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["suggested_task"], "A")
            self.assertEqual(before, {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in folder.iterdir()})
            (folder / "plan.md").write_text("# Legacy\n- Task 1\n- Task 2\n")
            self.assertIsNone(graph.read_plan(folder / "plan.md"))

    def test_malformed_explicit_graph_never_falls_back_to_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "plan.md"
            for content in ["```aao-task-graph\n{}\n```", "```aao-task-graph\n{", "```aao-task-graph\n[]\n```"]:
                p.write_text(content)
                with self.assertRaises(graph.GraphError):
                    graph.read_plan(p)

    def test_cli_errors_and_missing_session_hold(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            p = folder / "plan.json"
            p.write_text(json.dumps(plan()))
            command = [sys.executable, str(ROOT / "scripts/task_graph.py"), "--plan", str(p)]
            r = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(json.loads(r.stdout)["decision"], "hold")
            (folder / "session.json").write_text("{")
            r = subprocess.run(command + ["--session", str(folder / "session.json")],
                               text=True, capture_output=True)
            self.assertEqual(r.returncode, 2)

            self.assertIn("error", json.loads(r.stderr))
            p.write_text("{}")
            r = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(r.returncode, 2)

    def test_shipped_example_session_matches_graph(self):
        p = graph.read_plan(ROOT / "examples/task-graph/implementation-plan.md")
        s = json.loads((ROOT / "examples/task-graph/session.json").read_text())
        self.assertEqual(graph.advise(p, s)["suggested_task"], "B")


if __name__ == "__main__":
    unittest.main()
