#!/usr/bin/env python3
"""Capture a local check and verify scoped source freshness and exact JUnit tests."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import xml.etree.ElementTree as ET

SCHEMA = "aao-junit-evidence/1"
MAX_REPORT_BYTES = 32 * 1024 * 1024


class EvidenceError(ValueError):
    pass


def head(repo):
    try:
        return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                       stderr=subprocess.DEVNULL).decode().strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise EvidenceError("repo must have a readable Git HEAD") from exc


def relative(repo, value):
    if not isinstance(value, str) or not value.strip():
        raise EvidenceError("path must be a nonempty string")
    p = Path(value)
    if p.is_absolute() or ".." in p.parts or ".git" in p.parts:
        raise EvidenceError("paths must be repository-relative and exclude .git")
    target = repo / p
    for component in (target, *target.parents):
        if component == repo:
            break
        if component.is_symlink():
            raise EvidenceError("symlinks are unsupported")
    if not target.resolve().is_relative_to(repo):
        raise EvidenceError("path escapes repo")
    return target


def names(values, field):
    if (not isinstance(values, list) or not values or
            not all(isinstance(x, str) and x.strip() for x in values) or
            len(set(values)) != len(values)):
        raise EvidenceError(field + " requires unique nonempty strings")


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else _hash(stream)


def _hash(stream):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(65536), b""):
        h.update(chunk)
    return h.hexdigest()


def source_snapshot(repo, inputs):
    result = {}
    for name in inputs:
        path = relative(repo, name)
        if not path.exists():
            raise EvidenceError("source input missing: " + name)
        candidates = [path, *sorted(path.rglob("*"))] if path.is_dir() else [path]
        for item in candidates:
            key = item.relative_to(repo).as_posix()
            relative(repo, key)
            if item.is_dir():
                result[key + "/"] = "directory"
            elif item.is_file():
                result[key] = file_hash(item)
            else:
                raise EvidenceError("unsupported source entry")
    return result


def report_snapshot(repo, reports):
    result = {}
    for name in reports:
        path = relative(repo, name)
        if not path.exists():
            result[name] = None
        elif path.is_file() and path.stat().st_size <= MAX_REPORT_BYTES:
            st = path.stat()
            result[name] = {"sha256": file_hash(path), "mtime_ns": st.st_mtime_ns,
                            "ctime_ns": st.st_ctime_ns, "size": st.st_size}
        else:
            raise EvidenceError("report must be a regular file no larger than 32 MiB")
    return result


def validate_scope(repo, inputs, reports, record, log):
    names(inputs, "inputs")
    names(reports, "reports")
    sources = [relative(repo, name) for name in inputs]
    outputs = [relative(repo, name) for name in reports]
    outputs += [record, log]
    if len(set(outputs)) != len(outputs):
        raise EvidenceError("record, log and report paths must be distinct")
    for output in outputs:
        for source in sources:
            if output == source or output.is_relative_to(source):
                raise EvidenceError("output overlaps source scope")


def test_results(repo, reports):
    results = {}
    for name in reports:
        path = relative(repo, name)
        if not path.is_file() or path.stat().st_size > MAX_REPORT_BYTES:
            raise EvidenceError("missing or oversized JUnit report")
        data = path.read_bytes()
        # Restrict to UTF-8 JUnit, so declaration checks cannot be bypassed by NULs.
        try:
            text = data.decode("utf-8-sig")
            if "\x00" in text or re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.I):
                raise EvidenceError("JUnit declarations and entities are unsupported")
            root = ET.fromstring(text)
        except (UnicodeError, ET.ParseError) as exc:
            raise EvidenceError("invalid UTF-8 JUnit XML") from exc
        if root.tag not in ("testsuite", "testsuites"):
            raise EvidenceError("unsupported JUnit root")
        for case in root.iter("testcase"):
            class_name, test_name = case.get("classname"), case.get("name")
            if not class_name or not test_name:
                raise EvidenceError("testcase requires classname and name")
            ident = class_name + "#" + test_name
            skipped = (case.find("skipped") is not None or
                       case.get("status", "").lower() in ("notrun", "skipped", "disabled"))
            status = ("FAIL" if case.find("failure") is not None or case.find("error") is not None
                      else "NOT_RUN" if skipped else "PASS")
            results.setdefault(ident, []).append(status)
        # Fail on setup/teardown errors that have no matching testcase.
        for suite in root.iter():
            if suite.tag not in ("testsuite", "testsuites"):
                continue
            try:
                failed, errors = int(suite.get("failures", "0")), int(suite.get("errors", "0"))
                if failed < 0 or errors < 0:
                    raise ValueError("negative counter")
                if failed or errors or suite.find("error") is not None or suite.find("failure") is not None:
                    results.setdefault("<suite-error>", []).append("FAIL")
            except ValueError as exc:
                raise EvidenceError("invalid JUnit failure counters") from exc
    return results


def evaluate(repo, record, expected, module, variant):
    reasons = []
    freshness = "fresh"
    attachments = record.get("attachment_hashes", {})
    if not isinstance(attachments, dict):
        raise EvidenceError("invalid attachment hashes")
    for name, expected_hash in attachments.items():
        path = relative(repo, name)
        if not path.is_file() or not expected_hash or file_hash(path) != expected_hash:
            reasons.append("attachment_missing_or_changed")
            break
    if record["module"] != module or record["variant"] != variant or set(record["expected"]) != set(expected):
        reasons.append("requested_check_scope_mismatch")
    try:
        current = source_snapshot(repo, record["inputs"])
        fresh = (record["head_before"] == record["head_after"] == head(repo) and
                 record["source_before"] == record["source_after"] == current)
    except (OSError, EvidenceError):
        fresh = False
    if not fresh:
        freshness = "stale"
        reasons.append("source_or_head_changed")
    try:
        reports = report_snapshot(repo, record["reports"])
    except (OSError, EvidenceError):
        reports = {n: None for n in record["reports"]}
        reasons.append("reports_unreadable")
    if reports != record["reports_after"]:
        reasons.append("report_changed_or_missing")
    refreshed = all(reports[n] is not None and record["reports_before"].get(n) != reports[n]
                    for n in record["reports"])
    if not refreshed:
        reasons.append("reports_not_refreshed_by_attempt")
    if record["process"]["interrupted"]:
        reasons.append(record["process"]["interrupted"])
    try:
        actual = test_results(repo, record["reports"])
    except (OSError, EvidenceError) as exc:
        actual = {}
        reasons.append(str(exc))
    missing = [ident for ident in expected if ident not in actual]
    skipped = [ident for ident in expected if "NOT_RUN" in actual.get(ident, [])]
    failures = [ident for ident, values in actual.items() if "FAIL" in values]
    if missing:
        reasons.append("expected_tests_missing")
    if skipped:
        reasons.append("expected_tests_skipped")
    if failures:
        reasons.append("junit_failures")
    if record["process"]["exit_code"] not in (0, None):
        reasons.append("command_failed")
    # Stale/scope mismatch never describes the current code as tested.
    if not fresh or "requested_check_scope_mismatch" in reasons:
        status = "NOT_RUN"
    elif record["process"]["exit_code"] not in (0, None) or failures:
        status = "FAIL"
    elif any(x not in ("expected_tests_missing", "expected_tests_skipped") for x in reasons):
        status = "BLOCKED"
    elif missing or skipped:
        status = "NOT_RUN"
    else:
        status = "PASS"
    return {"schema": "aao-evidence-result/1", "status": status, "freshness": freshness,
            "reasons": reasons, "missing_tests": missing, "skipped_tests": skipped,
            "failed_tests": failures, "scope_limited": True}


def context(repo, inputs, reports, expected, module, variant, record):
    repo = Path(repo).resolve()
    names(expected, "expected")
    if any("#" not in x for x in expected) or not module or not variant:
        raise EvidenceError("module, variant and exact Class#test IDs are required")
    raw_record = Path(record)
    if raw_record.is_absolute():
        try:
            raw_record = (raw_record.parent.resolve() / raw_record.name).relative_to(repo)
        except ValueError as exc:
            raise EvidenceError("record must be inside repository") from exc
    target = relative(repo, str(raw_record))
    log = target.with_suffix(".log")
    validate_scope(repo, inputs, reports, target, log)
    return repo, target, log


def run(repo, inputs, reports, expected, module, variant, record, command, timeout=600, attachments=None):
    repo, record, log = context(repo, inputs, reports, expected, module, variant, record)
    if attachments:
        names(attachments, "attachments")
        validate_scope(repo, inputs, reports + attachments, record, log)
    if (not command or any(not isinstance(x, str) for x in command) or
            not math.isfinite(timeout) or timeout <= 0):
        raise EvidenceError("command and positive timeout required")
    if record.exists() or log.exists():
        raise EvidenceError("attempt already exists; choose a new record path")
    data = {"schema": SCHEMA, "module": module, "variant": variant, "inputs": inputs,
            "reports": reports, "expected": expected, "head_before": head(repo),
            "source_before": source_snapshot(repo, inputs),
            "reports_before": report_snapshot(repo, reports),
            "command_sha256": hashlib.sha256(json.dumps(command).encode("utf-8")).hexdigest(),
            "started_at": datetime.now(timezone.utc).isoformat()}
    record.parent.mkdir(parents=True, exist_ok=True)
    interrupted, exit_code = None, None
    with log.open("xb") as output:
        try:
            proc = subprocess.Popen(command, cwd=repo, stdout=output, stderr=subprocess.STDOUT,
                                    start_new_session=(os.name == "posix"))
            try:
                exit_code = proc.wait(timeout=timeout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
                interrupted = "command_timeout" if isinstance(exc, subprocess.TimeoutExpired) else "command_interrupted"
                try:
                    if os.name == "posix":
                        os.killpg(proc.pid, signal.SIGKILL)
                    else:
                        proc.kill()
                except ProcessLookupError:
                    pass
                proc.wait()
        except OSError:
            interrupted = "command_unavailable"
    data["process"] = {"exit_code": exit_code, "interrupted": interrupted}
    data["head_after"] = head(repo)
    try:
        data["source_after"] = source_snapshot(repo, inputs)
    except (OSError, EvidenceError):
        data["source_after"] = None
    try:
        data["reports_after"] = report_snapshot(repo, reports)
    except (OSError, EvidenceError):
        data["reports_after"] = {n: None for n in reports}
    data["log"] = log.relative_to(repo).as_posix()
    data["log_sha256"] = file_hash(log)
    if attachments:
        data["attachment_hashes"] = {name: file_hash(relative(repo, name))
                                    if relative(repo, name).is_file() else None for name in attachments}
    data["finished_at"] = datetime.now(timezone.utc).isoformat()
    result = evaluate(repo, data, expected, module, variant)
    data["result"] = result
    with record.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return result


def verify(repo, record, expected, module, variant, inputs=None):
    repo = Path(repo).resolve()
    raw = Path(record)
    if raw.is_absolute():
        try:
            raw = (raw.parent.resolve() / raw.name).relative_to(repo)
        except ValueError as exc:
            raise EvidenceError("record must be inside repository") from exc
    data = json.loads(relative(repo, str(raw)).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise EvidenceError("unsupported evidence schema")
    required = ("inputs", "reports", "expected", "module", "variant", "head_before", "head_after",
                "source_before", "source_after", "reports_before", "reports_after", "process", "log", "log_sha256")
    if any(k not in data for k in required):
        raise EvidenceError("incomplete evidence record")
    if not all(isinstance(data[k], str) and data[k].strip() for k in
               ("module", "variant", "head_before", "head_after", "log", "log_sha256")):
        raise EvidenceError("invalid record metadata")
    context(repo, data["inputs"], data["reports"], expected, module, variant, record)
    names(data["expected"], "record expected")
    if (not isinstance(data["process"], dict) or "interrupted" not in data["process"] or
            "exit_code" not in data["process"] or
            (data["process"]["exit_code"] is not None and type(data["process"]["exit_code"]) is not int) or
            data["process"]["interrupted"] not in (None, "command_timeout", "command_unavailable", "command_interrupted") or
            (data["process"]["exit_code"] is None and data["process"]["interrupted"] is None)):
        raise EvidenceError("invalid process record")
    if not all(isinstance(data[k], dict) for k in ("source_before", "reports_before", "reports_after")):
        raise EvidenceError("invalid snapshot record")
    if data["source_after"] is not None and not isinstance(data["source_after"], dict):
        raise EvidenceError("invalid source_after snapshot")
    if any(set(data[k]) != set(data["reports"]) for k in ("reports_before", "reports_after")):
        raise EvidenceError("incomplete report snapshot")
    result = evaluate(repo, data, expected, module, variant)
    if inputs is not None:
        names(inputs, "planned inputs")
        if set(inputs) != set(data["inputs"]):
            result["status"] = "NOT_RUN"
            result["reasons"].append("requested_input_scope_mismatch")
    log = relative(repo, data["log"])
    if not log.is_file() or file_hash(log) != data["log_sha256"]:
        result["status"] = "BLOCKED"
        result["reasons"].append("log_changed_or_missing")
    result["source_revision"] = data["head_after"]
    result["reports"] = data["reports"]
    result["log"] = data["log"]
    result["attachments"] = list(data.get("attachment_hashes", {}))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("run", "verify"):
        p = sub.add_parser(action)
        p.add_argument("--repo", type=Path, required=True)
        p.add_argument("--record", type=Path, required=True)
        p.add_argument("--module", required=True)
        p.add_argument("--variant", required=True)
        p.add_argument("--expect", action="append", required=True)
        p.add_argument("--input", action="append", required=(action == "run"))
        if action == "run":
            p.add_argument("--report", action="append", required=True)
            p.add_argument("--timeout", type=float, default=600)
            p.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        if args.action == "run":
            command = args.command[1:] if args.command[:1] == ["--"] else args.command
            result = run(args.repo, args.input, args.report, args.expect, args.module,
                         args.variant, args.record, command, args.timeout)
        else:
            result = verify(args.repo, args.record, args.expect, args.module, args.variant, args.input)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
