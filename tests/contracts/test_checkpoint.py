"""Local checkpoint under no_commit: nothing of the task may be missing from the patch."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import checkpoint

ENV = {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "T",
       "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        patch = mock.patch.dict(os.environ, ENV)
        patch.start()
        self.addCleanup(patch.stop)
        self.repo = self.root / "app"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        for name in ("View.kt", "Data.kt", "Gone.kt", "Old.kt"):
            (self.repo / name).write_text(name + "\n")
        (self.repo / ".gitignore").write_text(".project-orchestration/\nbuild/\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")

    def git(self, *args, repo=None):
        return subprocess.run(["git", "-C", str(repo or self.repo), *args], check=True,
                              capture_output=True, text=True).stdout

    def save(self, name="T1", task="APP-42"):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = checkpoint.main(["--repo", str(self.repo), "--task", task, "--name", name])
        return code, json.loads(out.getvalue() or err.getvalue())

    def edit(self):
        (self.repo / "View.kt").write_text("unstaged  \n")
        (self.repo / "Data.kt").write_text("staged\n")
        self.git("add", "Data.kt")
        (self.repo / "NewTest.kt").write_text("new\n")
        (self.repo / "icon.png").write_bytes(bytes(range(256)))
        (self.repo / "Gone.kt").unlink()
        self.git("mv", "Old.kt", "Renamed.kt")
        (self.repo / "build").mkdir()
        (self.repo / "build/out.txt").write_text("build output")

    def contents(self, repo):
        names = self.git("ls-files", "-co", "--exclude-standard", repo=repo).splitlines()
        return {n: (repo / n).read_bytes() for n in names if (repo / n).exists()}

    def test_restores_every_kind_of_change_in_a_clean_folder(self):
        self.edit()
        status = self.git("status", "--porcelain")
        code, result = self.save()
        self.assertEqual(code, 0, result)
        self.assertEqual(self.git("status", "--porcelain"), status, "the Dev's index must not move")
        clean = self.root / "clean"
        self.git("worktree", "add", "-q", "--detach", str(clean), result["head"])
        self.git("apply", "--binary", "--whitespace=nowarn", str(self.repo / result["patch"]), repo=clean)
        self.assertEqual(self.contents(clean), self.contents(self.repo))
        self.assertNotIn("build/out.txt", result["files"])

    def test_user_diff_settings_do_not_change_the_patch(self):
        self.git("config", "diff.noprefix", "true")
        self.git("config", "color.ui", "always")
        self.git("config", "diff.context", "0")
        self.git("config", "apply.whitespace", "fix")
        (self.repo / "Long.kt").write_text("".join(f"{n}\n" for n in range(20)))
        self.git("add", "-A")
        self.git("commit", "-qm", "long file")
        (self.repo / "Long.kt").write_text("".join(f"{n}\n" for n in range(20) if n != 9))
        self.test_restores_every_kind_of_change_in_a_clean_folder()

    def test_earlier_checkpoints_stay_out_when_the_folder_is_not_ignored(self):
        (self.repo / ".gitignore").write_text("build/\n")
        self.edit()
        self.save("T1")
        _, result = self.save("T2")
        self.assertFalse([f for f in result["files"] if f.startswith(".project-orchestration")])

    def test_secret_is_refused_and_nothing_is_written(self):
        (self.repo / "release.jks").write_text("x")
        code, result = self.save()
        self.assertEqual(code, 2)
        self.assertIn("release.jks", result["error"])
        self.assertFalse((self.repo / ".project-orchestration").exists())

    def test_nested_repository_is_refused_instead_of_lost(self):
        nested = self.repo / "lib"
        nested.mkdir()
        self.git("init", "-q", repo=nested)
        (nested / "Work.kt").write_text("x\n")
        self.git("add", "-A", repo=nested)
        self.git("commit", "-qm", "nested", repo=nested)
        code, result = self.save()
        self.assertEqual(code, 2)
        self.assertIn("lib", result["error"])

    def test_no_change_an_existing_name_and_a_bad_name(self):
        self.assertEqual(self.save()[1]["patch"], None)
        self.edit()
        self.assertEqual(self.save()[0], 0)
        self.assertEqual(self.save()[0], 2)
        self.assertEqual(self.save("../x")[0], 2)
        self.assertEqual(self.save("APP-1.2")[0], 0)


if __name__ == "__main__":
    unittest.main()
