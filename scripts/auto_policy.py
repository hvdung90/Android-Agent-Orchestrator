#!/usr/bin/env python3
"""Autonomous-mode policy and the diff rules a script can check.

The policy is always read from the base revision, never from the working tree or
the change under review, so a change cannot widen its own permission.

CI use (exit 0 = allowed or not an agent branch, 1 = held, 2 = cannot check):
  python3 auto_policy.py --repo . --base <base-sha> --head <head-sha> --branch <head-branch>
"""
from __future__ import annotations

import argparse
from fnmatch import fnmatchcase
import json
from pathlib import Path
import re
import subprocess
import sys

SCHEMA = "aao-autonomous/1"
POLICY_PATH = ".aao/autonomous.json"
MAX_FILES = 2  # FAST limit (workflows/fast.md); a policy may lower it, never raise it
KEYS = {"schema", "enabled", "work_branch_prefix", "state_branch_prefix", "max_files",
        "protected_paths", "approval_url_prefixes"}

# Always held for a human. A policy can add to this list, never remove from it.
PROTECTED = (
    ".aao/*", ".github/*", ".claude/*", ".git*", ".mcp.json", "claude.md", "agents.md", "codeowners",
    "*.gradle", "*.gradle.kts", "gradle/*", "gradle.properties", "gradlew*", "buildsrc/*", "build-logic/*",
    "*.versions.toml", "androidmanifest.xml", "*proguard*", "*.pro", "google-services.json", "*.sh",
    "schemas/*", "*/schemas/*", ".project-orchestration/*",
)
SECRET_FILES = (".agent-auth.yaml", "*.jks", "*.keystore", "*.p12", "*.pem", "local.properties",
                "keystore.properties", "signing.properties", "secrets.properties", "*.key", "*.pfx", "id_rsa*",
                "credentials*", "*service-account*.json", "*service_account*.json", ".netrc", ".npmrc", ".env", ".env.*")
SECRET_TEXT = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}"
    r"|\bATATT[A-Za-z0-9_=-]{20,}|\bfigd_[A-Za-z0-9_-]{20,}|\bxox[abeprs]-[A-Za-z0-9-]{10,}"
    r"|\bsk-ant-[A-Za-z0-9_-]{20,}|\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{35}"
    r"|\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.")


class PolicyError(ValueError):
    """The rules cannot be evaluated; callers must stop, never continue."""


def git(repo, *args, data=None, env=None):
    try:
        proc = subprocess.run(["git", "-C", str(repo), *args], input=data, env=env, capture_output=True)
    except OSError as exc:
        raise PolicyError("git is not available") from exc
    if proc.returncode:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise PolicyError(f"git {args[0]} failed: {detail or 'exit ' + str(proc.returncode)}")
    return proc.stdout


def text(repo, *args, **kwargs):
    return git(repo, *args, **kwargs).decode("utf-8", "replace").strip()


def load(repo, revision):
    """The policy committed at `revision`, or None when the file is absent."""
    commit = text(repo, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}")
    if not git(repo, "ls-tree", "-z", commit, "--", POLICY_PATH):
        return None
    try:
        policy = json.loads(git(repo, "show", f"{commit}:{POLICY_PATH}").decode("utf-8"))
    except ValueError as exc:
        raise PolicyError(f"{POLICY_PATH}: invalid JSON") from exc
    return validate(policy)


def validate(policy):
    if not isinstance(policy, dict) or policy.get("schema") != SCHEMA:
        raise PolicyError(f"{POLICY_PATH}: schema must be {SCHEMA}")
    unknown = set(policy) - KEYS
    if unknown or set(KEYS) - set(policy):
        raise PolicyError(f"{POLICY_PATH}: expected exactly the keys {', '.join(sorted(KEYS))}")
    if type(policy["enabled"]) is not bool:
        raise PolicyError(f"{POLICY_PATH}: enabled must be true or false")
    if type(policy["max_files"]) is not int or not 1 <= policy["max_files"] <= MAX_FILES:
        raise PolicyError(f"{POLICY_PATH}: max_files must be 1 to {MAX_FILES}")
    for key in ("work_branch_prefix", "state_branch_prefix"):
        value = policy[key]
        if not isinstance(value, str) or not re.fullmatch(r"(?:[A-Za-z0-9][A-Za-z0-9._-]*/)+", value):
            raise PolicyError(f"{POLICY_PATH}: {key} must look like 'claude/'")
    if policy["work_branch_prefix"].startswith(policy["state_branch_prefix"]):
        raise PolicyError(f"{POLICY_PATH}: work branches must not sit under the state prefix")
    for key in ("protected_paths", "approval_url_prefixes"):
        if not isinstance(policy[key], list) or not all(isinstance(x, str) and x.strip() for x in policy[key]):
            raise PolicyError(f"{POLICY_PATH}: {key} must be a list of nonempty strings")
    if any(not re.match(r"https://[^/\s]+/\S*/$", x) for x in policy["approval_url_prefixes"]):
        raise PolicyError(f"{POLICY_PATH}: approval_url_prefixes must be https URLs with a path, ending in /")
    return policy


def is_work_branch(policy, branch):
    return branch.startswith(policy["work_branch_prefix"]) and not branch.startswith(policy["state_branch_prefix"])


def matches(path, patterns):
    lowered = path.lower()
    name = lowered.rsplit("/", 1)[-1]
    return any(fnmatchcase(lowered, p.lower()) or fnmatchcase(name, p.lower()) for p in patterns)


def is_test(path):
    return re.search(r"(?:^|/)src/(?:test|androidTest|sharedTest)[A-Za-z0-9]*/", path) is not None


def module_of(path):
    return path.split("/src/", 1)[0] if "/src/" in path else "" if path.startswith("src/") else None


def changes(repo, base, head):
    """(path, modes) for everything `head` adds on top of its merge base."""
    fork = text(repo, "merge-base", base, head)
    raw = git(repo, "diff-tree", "-r", "-z", "--raw", "--no-renames", fork, head).split(b"\0")
    result = []
    for meta, path in zip(raw[0::2], raw[1::2]):
        fields = meta.decode().lstrip(":").split()
        result.append((path.decode("utf-8", "replace"), fields[:2]))
    return result


def secret_findings(repo, base, head):
    """Known secret shapes in any commit being published, later removals included.

    `--cc` shows only what a merge itself introduced, not what arrived from the base.
    """
    names = git(repo, "log", "--cc", "--format=", "--name-only", "-z", "--no-renames", f"{base}..{head}")
    paths = {x.strip("\n") for x in names.decode("utf-8", "replace").split("\0")} - {""}
    found = ["secret_file:" + p for p in sorted(paths) if matches(p, SECRET_FILES)]
    patch = git(repo, "log", "--cc", "-p", "--text", "--format=%B", "--no-ext-diff", "--no-textconv",
                f"{base}..{head}").decode("utf-8", "replace")
    if SECRET_TEXT.search(patch):
        found.append("secret_text_in_commits")
    return found


def diff_holds(repo, policy, base, head, task_docs=None):
    """Why this diff needs a human. An empty list means the diff rules pass."""
    rows = changes(repo, base, head)
    holds = [] if rows else ["no_changes"]
    protected = (*PROTECTED, *SECRET_FILES, *policy["protected_paths"])
    product, modules = [], set()
    for path, modes in rows:
        if any(mode in ("120000", "160000") for mode in modes):
            holds.append("symlink_or_submodule:" + path)
        elif "100755" in modes and modes[0] != modes[1]:
            holds.append("executable_mode:" + path)
        if matches(path, protected):
            holds.append("protected_path:" + path)
        if path.startswith(task_docs or "docs/ai/tasks/") and path.endswith(".md"):
            continue
        if not is_test(path):
            product.append(path)
        module = module_of(path)
        if module is None:
            holds.append("outside_module_source:" + path)
        else:
            modules.add(module)
    if len(product) > policy["max_files"]:
        holds.append(f"too_many_files:{len(product)}")
    if len(modules) > 1:
        holds.append("more_than_one_module")
    return holds + secret_findings(repo, base, head)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True, help="base revision; the policy is read from here")
    parser.add_argument("--head", required=True)
    parser.add_argument("--branch", required=True, help="head branch name")
    args = parser.parse_args(argv)
    try:
        base, head = (text(args.repo, "rev-parse", "--verify", "--end-of-options", f"{x}^{{commit}}")
                      for x in (args.base, args.head))
        policy = load(args.repo, base)
        prefixes = (policy["work_branch_prefix"], policy["state_branch_prefix"]) if policy else ()
        if not policy or not policy["enabled"] or not args.branch.startswith(prefixes):
            result = {"applies": False, "holds": []}
        else:
            holds = [] if is_work_branch(policy, args.branch) else ["state_branch_is_never_merged"]
            result = {"applies": True, "holds": holds + diff_holds(args.repo, policy, base, head)}
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps({"schema": "aao-autonomous-diff/1", **result}, ensure_ascii=False, indent=2))
    return 1 if result["holds"] else 0


if __name__ == "__main__":
    sys.exit(main())
