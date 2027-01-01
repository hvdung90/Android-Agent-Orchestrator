#!/usr/bin/env python3
"""Local rollback point under `no_commit`: one patch holding all unfinished work.

Plain `git diff` leaves out staged and new files. This writes every staged, unstaged,
new, renamed, deleted and binary change since HEAD to
`.project-orchestration/tasks/<task>/evidence/checkpoint-<name>.patch`. Ignored files
are left out. The Dev's index, files and branches are not touched and nothing is pushed.

Restore into a clean checkout of the printed `head`, never over the Dev's own edits:
  git worktree add --detach <folder> <head>
  git -C <folder> apply --binary --whitespace=nowarn <absolute path of the patch>
The patch keeps content, not which part was staged.

Exit: 0 written (`patch: null` = nothing to save), 2 refused or cannot run.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import tempfile
from typing import Optional

import auto_policy
import auto_state
from auto_policy import PolicyError, git, text
import evidence

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# Fixed options, so a Dev's own diff settings cannot produce a patch that does not apply.
DIFF = ("diff", "--binary", "--unified=3", "--full-index", "--no-renames", "--no-color", "--no-ext-diff",
        "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/")
OWN_STATE = ":(top,exclude).project-orchestration"


def save(repo: Path, task: str, name: str) -> dict:
    if not NAME.fullmatch(name):
        raise PolicyError("--name may hold only letters, digits, '.', '-' and '_'")
    target = evidence.relative(repo, auto_state.task_dir(task)) / "evidence" / f"checkpoint-{name}.patch"
    if target.exists():
        raise PolicyError(f"{target.name} already exists; use another --name")
    auto_state.require_saveable(repo)
    with tempfile.TemporaryDirectory() as folder:
        head, snapshot = auto_state.snapshot_code(repo, Path(folder))
    result = {"head": head, "patch": None, "files": [], "hidden_edits_not_saved": auto_state.hidden_files(repo)}
    if snapshot is None:
        return result
    names = git(repo, *DIFF, "--name-only", "-z", head, snapshot, "--", OWN_STATE)
    files = [x for x in names.decode("utf-8", "replace").split("\0") if x]
    if not files:
        return result
    nested = [path for path, modes in auto_policy.changes(repo, head, snapshot) if "160000" in modes]
    if nested:
        raise PolicyError("a nested repository or submodule cannot be held in a patch: " + ", ".join(nested))
    leaks = auto_policy.secret_findings(repo, head, snapshot)
    if leaks:
        raise PolicyError("refusing to write a checkpoint: " + ", ".join(leaks))
    patch = git(repo, *DIFF, head, snapshot, "--", OWN_STATE)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(patch)
    return {**result, "patch": target.relative_to(repo).as_posix(), "files": files}


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--name", required=True, help="e.g. the TDD task id")
    args = parser.parse_args(argv)
    try:
        repo = Path(text(args.repo, "rev-parse", "--show-toplevel")).resolve()
        result = save(repo, args.task, args.name)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc) or type(exc).__name__}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
