#!/usr/bin/env python3
"""Opt-in connected Android tests with explicit serial and discovered Gradle task."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import evidence


def find_adb(value=None):
    candidates = [value] if value else [shutil.which("adb")]
    if not value:
        candidates += [str(Path(p)/"platform-tools/adb") for p in
                       (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT")) if p]
        candidates.append(str(Path.home()/"Library/Android/sdk/platform-tools/adb"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return str(Path(candidate).resolve())
    return None


def adb_call(adb, args):
    try:
        p = subprocess.run([adb, *args], capture_output=True, text=True, timeout=10)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.TimeoutExpired):
        return None, "", "adb unavailable or timed out"


def probe(adb=None, serial=None):
    executable = find_adb(adb)
    result = {"schema": "aao-android-probe/1", "status": "BLOCKED", "adb": executable,
              "serial": serial, "devices": [], "reason": None}
    if not executable:
        result["reason"] = "adb_missing"
        return result
    code, out, err = adb_call(executable, ["devices", "-l"])
    result.update(detection_command=[executable, "devices", "-l"], detection_exit=code,
                  detection_output=(out+err)[:4096])
    if code != 0:
        result["reason"] = "adb_devices_failed"
        return result
    if "List of devices attached" not in out:
        result["reason"] = "adb_device_list_unreadable"
        return result
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] in ("device", "offline", "unauthorized", "recovery", "sideload", "bootloader"):
            result["devices"].append({"serial": parts[0], "state": parts[1]})
    if not isinstance(serial, str) or not serial.strip():
        result["reason"] = "serial_required"
        return result
    selected = [d for d in result["devices"] if d["serial"] == serial]
    if len(selected) != 1 or selected[0]["state"] != "device":
        result["reason"] = "selected_device_not_ready"
        return result
    code, state, _ = adb_call(executable, ["-s", serial, "get-state"])
    if code != 0 or state.strip() != "device":
        result["reason"] = "selected_device_state_failed"
        return result
    result.update(status="READY", reason=None)
    return result


def task_name(module, variant):
    if not isinstance(module, str) or not re.fullmatch(r"(?::[A-Za-z0-9_.-]+)+", module):
        raise ValueError("module requires an explicit Gradle path such as :app")
    if not isinstance(variant, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", variant):
        raise ValueError("variant requires its exact Gradle variant name")
    return "connected" + variant[0].upper() + variant[1:] + "AndroidTest"


def _worker(repo, adb, serial, module, variant, context_record, logcat):
    """Executed only as a child of evidence.run, inside its timeout process group."""
    repo = Path(repo).resolve()
    name = task_name(module, variant)
    context_path = evidence.relative(repo, context_record)
    context = {"schema": "aao-android-context/1", "serial": serial, "module": module,
               "variant": variant, "task": module+":"+name, "status": "BLOCKED",
               "reason": None, "logcat": {"status": "not_requested"}}
    exit_code = 2
    try:
        preflight = probe(adb, serial)
        if preflight["status"] != "READY":
            context["reason"] = preflight["reason"]
        else:
            env = os.environ.copy()
            env["ANDROID_SERIAL"] = serial
            wrapper = str(repo/"gradlew")
            # No new process session. The evidence timeout kills this entire group.
            discovery = subprocess.run([wrapper, module+":tasks", "--all", "--console=plain", "--no-daemon"],
                                       cwd=repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            print(discovery.stdout, end="", flush=True)
            pattern = r"^\s*(?:" + re.escape(name) + "|" + re.escape(module+":"+name) + r")(?:\s+-.*)?\s*$"
            if discovery.returncode != 0:
                context["reason"] = "gradle_discovery_failed"
            elif not re.search(pattern, discovery.stdout, re.M):
                context["reason"] = "gradle_task_not_discovered"
            elif probe(adb, serial)["status"] != "READY":
                context["reason"] = "device_lost_before_tests"
            else:
                completed = subprocess.run([wrapper, module+":"+name, "--console=plain", "--no-daemon", "--rerun-tasks"],
                                           cwd=repo, env=env)
                context["gradle_exit"] = completed.returncode
                postflight = probe(adb, serial)
                if postflight["status"] != "READY":
                    context["reason"] = "device_lost_after_tests"
                else:
                    context.update(status="PASS" if completed.returncode == 0 else "FAIL",
                                   reason=None if completed.returncode == 0 else "gradle_test_failed")
                    exit_code = 0 if completed.returncode == 0 else 1
        if logcat and context["status"] != "PASS":
            code, help_text, _ = adb_call(adb, ["-s", serial, "logcat", "--help"])
            if code == 0 and all(flag in help_text for flag in ("-d", "-v", "-t")):
                code, text, _ = adb_call(adb, ["-s", serial, "logcat", "-d", "-v", "threadtime", "-t", "200", "*:E"])
                if code == 0:
                    logpath = context_path.with_suffix(".logcat.txt")
                    with logpath.open("x", encoding="utf-8") as f:
                        f.write(text)
                    context["logcat"] = {"status": "captured", "path": logpath.relative_to(repo).as_posix()}
                else:
                    context["logcat"] = {"status": "failed"}
            else:
                context["logcat"] = {"status": "unsupported_or_unavailable"}
    except (OSError, ValueError):
        context.update(status="BLOCKED", reason="android_execution_error")
        exit_code = 2
    with context_path.open("x", encoding="utf-8") as f:
        json.dump(context, f, indent=2)
        f.write("\n")
    return exit_code


def run(repo, adb, serial, module, variant, inputs, reports, expected, record, timeout=600, logcat=False):
    repo, target, log = evidence.context(repo, inputs, reports, expected, module, variant, record)
    task_name(module, variant)
    context_path = target.with_suffix(".android.json")
    context_name = context_path.relative_to(repo).as_posix()
    evidence.validate_scope(repo, inputs, reports+[context_name], target, log)
    if any(p.exists() for p in (target, log, context_path, context_path.with_suffix(".logcat.txt"))):
        raise ValueError("attempt or Android context already exists")
    wrapper = evidence.relative(repo, "gradlew")
    if not wrapper.is_file() or not os.access(wrapper, os.X_OK):
        return {"status": "BLOCKED", "reason": "executable_gradlew_missing"}
    readiness = probe(adb, serial)
    if readiness["status"] != "READY":
        return readiness
    command = [sys.executable, str(Path(__file__).resolve()), "_worker", "--repo", str(repo),
               "--adb", readiness["adb"], "--serial", serial, "--module", module,
               "--variant", variant, "--context-record", context_name]
    if logcat:
        command.append("--logcat")
    result = evidence.run(repo, inputs, reports, expected, module, variant, target, command,
                          timeout=timeout, attachments=[context_name])
    context = json.loads(context_path.read_text(encoding="utf-8")) if context_path.is_file() else None
    status = result["status"]
    if context is None or context.get("status") == "BLOCKED":
        status = "BLOCKED"
    return {"schema": "aao-android-result/1", "status": status,
            "reason": context.get("reason") if context else "android_context_missing",
            "evidence": result, "android_context": context, "context_record": context_name,
            "record": target.relative_to(repo).as_posix()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    for action in ("probe", "run", "_worker"):
        p = subs.add_parser(action)
        p.add_argument("--adb")
        p.add_argument("--serial", required=action != "probe")
        if action != "probe":
            p.add_argument("--repo", required=True, type=Path)
            p.add_argument("--module", required=True)
            p.add_argument("--variant", required=True)
            p.add_argument("--logcat", action="store_true")
        if action == "_worker":
            p.add_argument("--context-record", required=True)
        if action == "run":
            p.add_argument("--input", action="append", required=True)
            p.add_argument("--report", action="append", required=True)
            p.add_argument("--expect", action="append", required=True)
            p.add_argument("--record", type=Path, required=True)
            p.add_argument("--timeout", type=float, default=600)
    args = parser.parse_args(argv)
    try:
        if args.action == "_worker":
            return _worker(args.repo, args.adb, args.serial, args.module, args.variant, args.context_record, args.logcat)
        if args.action == "probe":
            result = probe(args.adb, args.serial)
        else:
            result = run(args.repo, args.adb, args.serial, args.module, args.variant, args.input,
                         args.report, args.expect, args.record, args.timeout, args.logcat)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["status"] in ("PASS", "READY") else 1


if __name__ == "__main__":
    sys.exit(main())
