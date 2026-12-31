import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/ui_scenario.py"
sys.path.insert(0, str(ROOT / "scripts"))
import evidence  # noqa: E402

# Stands in for `mobile-runner run SCENARIO OUT`; behaviour comes from FAKE_MODE.
FAKE = """#!/usr/bin/env python3
import os, sys, pathlib
out = pathlib.Path(sys.argv[-1]); out.mkdir(parents=True, exist_ok=True)
mode = os.environ.get("FAKE_MODE", "pass")
if mode == "pass": (out / "step-003.png").write_bytes(b"png")
elif mode == "unmatched": print('{"step":3,"tool":"tap_and_observe","result":{"tapped":true,"matched":false}}')
elif mode == "unseen": print('{"step":3,"tool":"run_matrix","result":{"ok":true,"rows":[{"observation_error":"x"}]}}')
elif mode == "fail": sys.exit("Error: step 2 (wait_for): label not found <Count 1>")
elif mode == "nodevice": sys.exit("Error: step 1 (start_android): no AVD named Pixel")
"""
CHECK = {"name": "wait_for", "arguments": {"label": "Count 1"}}
INSTALL = {"name": "install", "arguments": {"path": "app.apk"}}
TAP = {"name": "tap_element", "arguments": {"label": "Count 0"}}


class UiScenarioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name).resolve()
        fake = self.repo / "fake-runner"
        fake.write_text(FAKE)
        fake.chmod(0o755)
        self.write([INSTALL, TAP, CHECK, {"name": "screenshot"}, {"name": "stop"}])

    def write(self, steps):
        (self.repo / "scenario.json").write_text(json.dumps(steps))

    def command(self, out="build/ui", runner=None, *extra):
        return [sys.executable, str(SCRIPT), "--scenario", "scenario.json", "--case", "CounterUI#increments",
                "--out", out, "--runner", runner or str(self.repo / "fake-runner"), *extra]

    def call(self, mode="pass", **kwargs):
        return subprocess.run(self.command(**kwargs), cwd=self.repo, capture_output=True, text=True,
                              env={**os.environ, "FAKE_MODE": mode})

    def report(self):
        return self.repo / "build/ui/report.xml"

    def results(self):
        return evidence.test_results(self.repo, ["build/ui/report.xml"])

    def test_pass_writes_a_junit_case_evidence_can_read(self):
        self.assertEqual(self.call().returncode, 0)
        self.assertIn("CounterUI#increments", self.results())
        self.assertNotIn("<failure", self.report().read_text())

    def test_failed_check_is_a_junit_failure(self):
        self.assertEqual(self.call("fail").returncode, 1)
        self.assertIn("<failure", self.report().read_text())
        self.assertIn("CounterUI#increments", self.results())

    def test_unmet_expectation_fails_even_when_the_runner_exits_zero(self):
        for mode in ("unmatched", "unseen"):
            self.assertEqual(self.call(mode).returncode, 1, mode)
            self.assertIn("<failure", self.report().read_text())

    def test_not_run_is_never_a_pass_in_the_evidence_record(self):
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "b",
                        "--allow-empty"], cwd=self.repo, check=True)
        result = evidence.run(self.repo, ["scenario.json"], ["build/ui/report.xml"], ["CounterUI#increments"],
                              ":app", "debug", "evidence/one.json", self.command(runner="/no/such/runner"))
        self.assertNotEqual(result["status"], "PASS", result)
        self.assertIn("NOT_RUN:", (self.repo / "evidence/one.log").read_text())

    def test_device_that_did_not_start_leaves_no_result(self):
        self.call()
        self.assertEqual(self.call("nodevice").returncode, 2)
        self.assertFalse(self.report().exists())

    def test_missing_runner_removes_the_old_pass(self):
        self.call()
        self.assertEqual(self.call(runner="/no/such/runner").returncode, 2)
        self.assertFalse(self.report().exists())

    def test_old_screenshots_are_removed(self):
        self.call()
        self.call("fail")
        self.assertFalse((self.repo / "build/ui/step-003.png").exists())

    def test_scenario_must_end_with_a_check(self):
        for steps in ([INSTALL, TAP, {"name": "screenshot"}], [INSTALL, CHECK, TAP], [], [INSTALL],
                      [TAP, CHECK], [CHECK, INSTALL]):
            self.write(steps)
            self.assertEqual(self.call().returncode, 2, steps)
            self.assertFalse(self.report().exists())

    def test_check_inside_a_matrix_counts(self):
        self.write([{"name": "run_matrix", "arguments": {"targets": ["a"], "steps": [INSTALL, TAP, CHECK]}}])
        self.assertEqual(self.call().returncode, 0)

    def test_output_stays_out_of_task_state_and_outside_paths(self):
        for out in (".project-orchestration/tasks/A-1/ui", "../elsewhere", str(self.repo / "abs")):
            self.assertEqual(self.call(out=out).returncode, 2, out)

    def test_failed_build_leaves_no_result(self):
        gradlew = self.repo / "gradlew"
        gradlew.write_text("#!/bin/sh\nexit 1\n")
        gradlew.chmod(0o755)
        done = subprocess.run(
            self.command("build/ui", None, "--gradle-task", ":app:assembleDebug"),
            cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)
        self.assertFalse(self.report().exists())

    def test_two_identical_runs_both_pass_as_evidence(self):
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "b",
                        "--allow-empty"], cwd=self.repo, check=True)
        for attempt in ("one", "two"):
            result = evidence.run(self.repo, ["scenario.json"], ["build/ui/report.xml"], ["CounterUI#increments"],
                                  ":app", "debug", f"evidence/{attempt}.json", self.command())
            self.assertEqual(result["status"], "PASS", result)


if __name__ == "__main__":
    unittest.main()
