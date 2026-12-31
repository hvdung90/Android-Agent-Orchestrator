#!/usr/bin/env python3
"""Opt-in: run a mobile-runner UI scenario and report it as one JUnit testcase.

Use it as the command of `evidence.py run`; see refs/ui-testing.md.
Exit 0 passed, 1 a step failed, 2 not run (no report is left behind).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

PASSIVE = ("screenshot", "stop", "snapshot", "device_logs")
SETUP_FAILURE = re.compile(r"step \d+ \((start_android|start_ios|start_pair|wait_ready)\)")


class NotRun(Exception):
    pass


def actions(steps):
    """Steps that act or check, in order, with run_matrix flattened."""
    for step in steps if isinstance(steps, list) else []:
        if not isinstance(step, dict) or step.get("name") in PASSIVE:
            continue
        arguments = step.get("arguments") or {}
        if step.get("name") == "run_matrix":
            yield from actions(arguments.get("steps"))
        else:
            yield step.get("name"), arguments


def proves_something(steps):
    """It installs the build and its last action-or-check is a check."""
    done = list(actions(steps))
    if not done or "install" not in [name for name, _ in done]:
        return False
    name, arguments = done[-1]
    return name == "wait_for" or (name == "tap_and_observe" and bool(arguments.get("expect")))


def unmet(value):
    """mobile-runner can exit 0 with an expectation that was not met."""
    if isinstance(value, dict):
        return value.get("matched") is False or "observation_error" in value or any(map(unmet, value.values()))
    return isinstance(value, list) and any(map(unmet, value))


def unmet_step(output):
    for line in output.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if unmet(row):
            return f"expectation not met at step {row.get('step') if isinstance(row, dict) else '?'}"
    return None


def output_dir(repo, value):
    path = Path(value)
    target = (repo / path).resolve()
    if path.is_absolute() or target == repo or not target.is_relative_to(repo):
        raise NotRun("--out must be a folder inside the repository")
    if target.relative_to(repo).parts[0] in (".git", ".project-orchestration"):
        raise NotRun("--out must be outside .git and .project-orchestration: screenshots are never saved with task state")
    return target


def write_report(path, case, seconds, failure):
    classname, name = case
    suite = ET.Element("testsuite", name="ui-scenario", tests="1", failures="1" if failure else "0",
                       timestamp=str(time.time_ns()))
    testcase = ET.SubElement(suite, "testcase", classname=classname, name=name, time=f"{seconds:.3f}")
    if failure:
        ET.SubElement(testcase, "failure", message=failure)
    ET.ElementTree(suite).write(path, encoding="utf-8", xml_declaration=True)


def run(args, repo):
    out = output_dir(repo, args.out)
    report = out / "report.xml"
    report.unlink(missing_ok=True)
    for old in out.glob("step-*.png"):
        old.unlink()
    case = args.case.split("#")
    if len(case) != 2 or not all(case):
        raise NotRun("--case must look like ScreenUI#behaviour")
    try:
        steps = json.loads((repo / args.scenario).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise NotRun(f"unreadable scenario: {exc}") from exc
    if not proves_something(steps):
        raise NotRun("scenario must install the build and end with wait_for (or tap_and_observe with expect)")
    runner = shutil.which(args.runner)
    if not runner:
        raise NotRun(f"runner not found: {args.runner}")
    if args.gradle_task and subprocess.run(["./gradlew", args.gradle_task], cwd=repo).returncode != 0:
        raise NotRun("build failed")
    out.mkdir(parents=True, exist_ok=True)
    join = ["--join"] if args.join else []
    started = time.monotonic()
    done = subprocess.run([runner, "run", *join, args.scenario, str(out)], cwd=repo,
                          capture_output=True, text=True, errors="replace")
    sys.stdout.write(done.stdout)
    sys.stderr.write(done.stderr)
    failure = unmet_step(done.stdout)
    if done.returncode != 0:
        if SETUP_FAILURE.search(done.stderr):
            raise NotRun("the device did not start")
        lines = done.stderr.strip().splitlines()
        failure = lines[-1][:500] if lines else f"runner exit {done.returncode}"
    write_report(report, case, time.monotonic() - started, failure)
    return 1 if failure else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenario", required=True, help="scenario JSON, relative to the app repository")
    parser.add_argument("--case", required=True, help="testcase ID, ScreenUI#behaviour")
    parser.add_argument("--out", required=True, help="ignored folder for report.xml and screenshots")
    parser.add_argument("--runner", default="mobile-runner")
    parser.add_argument("--gradle-task", help="build the APK first, e.g. :app:assembleDebug")
    parser.add_argument("--join", action="store_true", help="use the devices of a running Studio")
    args = parser.parse_args(argv)
    try:
        return run(args, Path.cwd().resolve())
    except (NotRun, OSError) as exc:
        print(f"NOT_RUN: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
