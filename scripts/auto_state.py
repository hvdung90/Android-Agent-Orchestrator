"""Durable task state on a side branch, so a discarded machine loses no progress.

Each save is one commit on `<state_branch_prefix><task_id>`. Its tree holds only
the task's own files; its last parent is the code as it stood, unfinished edits
included. Pushes are plain fast-forwards: when someone else saved in between, the
push is refused, which is what stops two writers on one task.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

import auto_policy
from auto_policy import PolicyError, git, text
import evidence

SCHEMA = "aao-task-state/1"
SUFFIXES = (".json", ".jsonl", ".md", ".txt")
MAX_FILE = 1024 * 1024
MAX_TOTAL = 10 * MAX_FILE


def task_dir(task):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", task) or ".." in task or task.endswith((".", ".lock")):
        raise PolicyError("task id may use letters, digits, '.', '_' and '-' only")
    return f".project-orchestration/tasks/{task}"


def read_session(repo, task):
    path = evidence.relative(repo, task_dir(task) + "/session.json")
    try:
        session = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise PolicyError("this task has no local session.json; run restore first") from exc
    if not isinstance(session, dict) or session.get("task_id") != task:
        raise PolicyError("session.json does not belong to this task")
    return session


def write_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".aao-")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def write_session(repo, task, session):
    updated = {**session, "updated_at": now()}
    write_file(evidence.relative(repo, task_dir(task) + "/session.json"),
               (json.dumps(updated, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return updated


def now():
    return datetime.now(timezone.utc).isoformat()


def local_ref(task):
    return "refs/aao/state/" + task


def local_state(repo, task):
    return text(repo, "for-each-ref", "--format=%(objectname)", local_ref(task)) or None


def pending_ref(task):
    return "refs/aao/pending/" + task


def remote_state(repo, remote, policy, task):
    """The published state. Adopts our own save when only its confirmation was lost."""
    row = text(repo, "ls-remote", remote, "refs/heads/" + policy["state_branch_prefix"] + task)
    published = row.split()[0] if row else None
    if published and published == text(repo, "for-each-ref", "--format=%(objectname)", pending_ref(task)):
        git(repo, "update-ref", local_ref(task), published)
    return published


def require_ignored(repo):
    try:
        git(repo, "check-ignore", "-q", "--no-index", ".project-orchestration/tasks")
    except PolicyError as exc:
        raise PolicyError("add .project-orchestration/ to the repository's .gitignore first") from exc


def dirty(repo):
    return bool(git(repo, "status", "--porcelain", "-z", "--untracked-files=all",
                    "--ignore-submodules=none"))


def current_branch(repo):
    branch = text(repo, "branch", "--show-current")
    if not branch:
        raise PolicyError("detached HEAD; check out the task branch first")
    return branch


def collect(repo, task):
    root = evidence.relative(repo, task_dir(task))
    kept, omitted, total = {}, [], 0
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if path.is_dir() and not path.is_symlink():
            continue
        if path.is_symlink() or path.suffix not in SUFFIXES or path.stat().st_size > MAX_FILE:
            omitted.append(name)
            continue
        data = path.read_bytes()
        if auto_policy.SECRET_TEXT.search(data.decode("utf-8", "replace")):
            raise PolicyError(f"{name} looks like it contains a secret; remove it before saving")
        total += len(data)
        kept[name] = data
    if total > MAX_TOTAL:
        raise PolicyError("task files exceed 10 MiB; move large output out of the task directory")
    return kept, omitted


def require_saveable(repo):
    """Refuse states a single commit cannot hold, instead of losing part of them."""
    for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply"):
        if (repo / text(repo, "rev-parse", "--git-path", name)).exists():
            raise PolicyError("finish or abort the merge, rebase or cherry-pick first")
    rows = git(repo, "status", "--porcelain=v2", "-z", "--ignore-submodules=none").decode("utf-8", "replace")
    if any(re.match(r"[12u] \S+ S", row) for row in rows.split("\0")):
        raise PolicyError("a submodule has changes that cannot be saved here; publish them in their own repository")


def hidden_files(repo):
    """Files whose local edits Git was told to ignore; their content is never saved."""
    rows = git(repo, "ls-files", "-v", "-z").decode("utf-8", "surrogateescape").split("\0")
    return [row[2:] for row in rows if row and (row[0] == "S" or row[0].islower()) and (repo / row[2:]).exists()]


def snapshot_code(repo, scratch):
    """HEAD, or a commit on top of it holding the uncommitted edits.

    Starts from a copy of the real index: it knows force-added files and the files
    a Dev hid with skip-worktree / assume-unchanged, often because of local keys.
    """
    head = text(repo, "rev-parse", "HEAD")
    env = {**os.environ, "GIT_INDEX_FILE": str(scratch / "code")}
    index = repo / text(repo, "rev-parse", "--git-path", "index")
    if index.exists():
        shutil.copyfile(index, scratch / "code")
    git(repo, "add", "-A", "--", ":/", env=env)
    tree = text(repo, "write-tree", env=env)
    if tree == text(repo, "rev-parse", head + "^{tree}"):
        return head, None
    return head, text(repo, "commit-tree", tree, "-p", head, "-m", "wip: unfinished AAO task state")


def save(repo, remote, policy, task, base):
    require_ignored(repo)
    session = read_session(repo, task)
    branch = current_branch(repo)
    if session.get("branch") != branch:
        raise PolicyError("the checked-out branch is not session.json.branch")
    if branch == base:
        raise PolicyError("task work must not sit on the base branch")
    require_saveable(repo)
    published = remote_state(repo, remote, policy, task)
    previous = local_state(repo, task)
    if previous != published:
        raise PolicyError("the saved state moved: another person or session owns this task now. Stop, then restore")
    kept, omitted = collect(repo, task)
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder)
        head, wip = snapshot_code(repo, scratch)
        base_ref = f"refs/remotes/{remote}/{base}"
        rows = auto_policy.changes(repo, base_ref, wip or head)
        if any("160000" in modes for _, modes in rows):
            raise PolicyError("a changed submodule or nested repository cannot be saved here")
        leaks = auto_policy.secret_findings(repo, base_ref, wip or head)
        if leaks:
            raise PolicyError("refusing to publish: " + ", ".join(leaks))
        manifest = {"schema": SCHEMA, "task_id": task, "branch": branch, "head": head, "wip": wip,
                    "omitted": omitted, "saved_at": now()}
        env = {**os.environ, "GIT_INDEX_FILE": str(scratch / "state")}
        files = {"manifest.json": json.dumps(manifest, indent=2).encode(),
                 **{"task/" + name: data for name, data in kept.items()}}
        for name, data in files.items():
            blob = text(repo, "hash-object", "-w", "--stdin", data=data)
            git(repo, "update-index", "--add", "--cacheinfo", f"100644,{blob},{name}", env=env)
        tree = text(repo, "write-tree", env=env)
    parents = [arg for sha in (previous, wip or head) if sha for arg in ("-p", sha)]
    commit = text(repo, "commit-tree", tree, *parents, "-m", f"chore: save AAO state for {task}")
    git(repo, "update-ref", pending_ref(task), commit)
    git(repo, "push", "--quiet", "--no-follow-tags", remote,
        f"{commit}:refs/heads/{policy['state_branch_prefix']}{task}")
    git(repo, "update-ref", local_ref(task), commit)
    new = git(repo, "ls-files", "--others", "--exclude-standard", "-z").decode("utf-8", "replace").split("\0")
    return {"saved": commit, "head": head, "unfinished_edits": wip is not None, "omitted": omitted,
            "hidden_edits_not_saved": hidden_files(repo), "untracked_files_published": [x for x in new if x]}


def blob(repo, commit, name):
    return git(repo, "cat-file", "blob", f"{commit}:{name}")


def is_saved(repo, task, state):
    """Whether the local session is exactly what `state` holds."""
    path = evidence.relative(repo, task_dir(task) + "/session.json")
    return state is not None and path.read_bytes() == blob(repo, state, "task/session.json")


def is_known(repo, target, name, states):
    current = text(repo, "hash-object", "--stdin", data=target.read_bytes())
    return current in {tree_blob(repo, state, name) for state in states if state}


def is_ancestor(repo, older, newer):
    return text(repo, "merge-base", older, newer) == older


def tree_blob(repo, commit, path):
    row = git(repo, "--literal-pathspecs", "ls-tree", "-z", commit, "--", path).decode("utf-8", "replace")
    return row.split()[2] if row else None


def require_recoverable(repo, commits):
    """No file the checkout would replace may hold content that exists nowhere else."""
    head = text(repo, "rev-parse", "HEAD")
    names = {name for commit in commits for name in git(
        repo, "diff-tree", "-r", "-z", "--name-only", "--no-renames", head, commit
    ).decode("utf-8", "surrogateescape").split("\0") if name}
    for name in sorted(names):
        path = repo / name
        blocked = any(p.is_symlink() or (p.exists() and not p.is_dir()) for p in path.parents
                      if p != repo and repo in p.parents)
        if blocked or path.is_dir() and not path.is_symlink():
            if any(tree_blob(repo, c, name) for c in commits) and tree_blob(repo, head, name) is None:
                raise PolicyError(f"{name} is in the way locally; move it before restoring")
            continue
        if path.is_symlink():
            current = text(repo, "hash-object", "--stdin", data=os.fsencode(os.readlink(path)))
        elif path.exists():
            current = text(repo, "hash-object", f"--path={name}", "--stdin", data=path.read_bytes())
        else:
            continue
        if current not in {tree_blob(repo, c, name) for c in (head, *commits)}:
            raise PolicyError(f"{name} has local content that was never committed; move it before restoring")


def restore(repo, remote, policy, task, base):
    folder = task_dir(task)
    state = remote_state(repo, remote, policy, task)
    if state is None:
        raise PolicyError("no saved state for this task")
    if dirty(repo):
        raise PolicyError("the working tree has uncommitted changes; restore needs a clean checkout")
    incoming = "refs/aao/incoming/" + task
    git(repo, "fetch", "--quiet", "--no-tags", remote,
        f"+refs/heads/{policy['state_branch_prefix']}{task}:{incoming}")
    state = text(repo, "rev-parse", incoming)
    manifest = json.loads(blob(repo, state, "manifest.json"))
    if manifest.get("schema") != SCHEMA or manifest.get("task_id") != task:
        raise PolicyError("saved state is not readable by this version")
    branch, head, wip = manifest["branch"], manifest["head"], manifest["wip"]
    git(repo, "check-ref-format", "--branch", branch)
    if branch == base or branch.startswith("-"):
        raise PolicyError("saved state names an invalid work branch")
    for sha in filter(None, (head, wip)):
        if not re.fullmatch(r"[0-9a-f]{40,64}", sha) or not is_ancestor(repo, sha, state):
            raise PolicyError("saved state points outside its own history")
    existing = text(repo, "for-each-ref", "--format=%(objectname)", "refs/heads/" + branch)
    if existing and not is_ancestor(repo, existing, head):
        raise PolicyError(f"local branch {branch} has commits the saved state does not; reconcile them by hand")
    names = git(repo, "ls-tree", "-r", "-z", "--name-only", state, "--", "task/").decode("utf-8").split("\0")
    targets = {name: evidence.relative(repo, f"{folder}/{name[5:]}") for name in names if name}
    previous = local_state(repo, task)
    for name, target in targets.items():
        if target.exists() and not is_known(repo, target, name, (state, previous)):
            raise PolicyError(f"{target.name} has changes that were never saved; reconcile them by hand")
    if (existing and existing != head and not auto_policy.is_work_branch(policy, branch)
            and branch != text(repo, "branch", "--show-current")):
        raise PolicyError(f"check out {branch} first; restore does not move other branches")
    require_recoverable(repo, [x for x in (head, wip) if x])
    git(repo, "checkout", "--quiet", "-B", branch, head)
    if wip:
        git(repo, "restore", f"--source={wip}", "--worktree", "--", ":/")
    for name, target in targets.items():
        write_file(target, blob(repo, state, name))
    git(repo, "update-ref", local_ref(task), state)
    return {"restored": state, "branch": branch, "head": head, "unfinished_edits": wip is not None,
            "omitted": manifest["omitted"], "saved_at": manifest["saved_at"],
            "next": "review with resume.py; rerun local checks, test output is not carried over"}
