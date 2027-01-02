"""Autonomous run mode against real Git remotes and real local evidence."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import auto_policy
import auto_run
import auto_state
import evidence

TASK, BRANCH = "APP-42", "claude/aao/APP-42"
SOURCE, TEST = "search/src/main/A.kt", "search/src/test/ATest.kt"
POLICY = {**json.loads((ROOT / "templates/autonomous/autonomous.json").read_text()), "enabled": True,
          "approval_url_prefixes": ["https://team.example/browse/"]}
REPORT = ("from pathlib import Path; Path('build').mkdir(exist_ok=True); Path('build/t.xml')"
          ".write_text('<testsuite><testcase classname=\"ATest\" name=\"back\"/></testsuite>')")
ENV = {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "T",
       "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        patch = mock.patch.dict(os.environ, ENV)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ["AAO_RUN_MODE"] = "auto"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.root / "remote")], check=True)
        self.repo = self.clone("agent")
        self.write(SOURCE, "old")
        self.write(".gitignore", ".project-orchestration/\nbuild/\n")
        self.write(".aao/autonomous.json", json.dumps(POLICY))
        self.commit("base")
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("checkout", "-q", "-B", BRANCH)

    def clone(self, name):
        subprocess.run(["git", "clone", "-q", str(self.root / "remote"), str(self.root / name)],
                       check=True, capture_output=True)
        return self.root / name

    def git(self, *args, repo=None):
        return subprocess.run(["git", "-C", str(repo or self.repo), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def write(self, name, value, repo=None):
        path = (repo or self.repo) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)

    def commit(self, message="change"):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def session(self, repo=None, **changes):
        path = (repo or self.repo) / f".project-orchestration/tasks/{TASK}/session.json"
        if path.exists():
            data = json.loads(path.read_text())
        else:
            data = {"task_id": TASK, "run_mode": "auto", "workflow_mode": "fast", "branch": BRANCH,
                    "stage_id": "6_qa_gate", "stage_reached": 6, "stage_status": "complete", "blocker": None,
                    "code_owner": "agent", "requirements_approved": True, "approval_source": "jira:APP-42@2026-12-31",
                    "failed_fix_rounds": {}, "fix_round_limit": None,
                    "fast_checks": {"search": {"module": ":search", "variant": "debug", "expected": ["ATest#back"],
                        "inputs": ["search/src"], "record": f".project-orchestration/tasks/{TASK}/evidence/run.json"}}}
        data.update(changes)
        self.write(str(path.relative_to(repo or self.repo)), json.dumps(data), repo)
        return data

    def dev(self, *args, **kwargs):
        with mock.patch.dict(os.environ, {"AAO_RUN_MODE": "dev"}):
            return self.cli(*args, **kwargs)

    def cli(self, action, *args, repo=None, task=TASK):
        out, err = io.StringIO(), io.StringIO()
        argv = [action, "--repo", str(repo or self.repo), *(["--task", task] if task else []), *args]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = auto_run.main(argv)
        return code, json.loads(out.getvalue() or err.getvalue())

    def ready(self):
        """A finished FAST task: committed change, passing evidence, saved state."""
        self.write(SOURCE, "new")
        self.write(TEST, "test")
        self.commit()
        self.session()
        result = evidence.run(self.repo, ["search/src"], ["build/t.xml"], ["ATest#back"], ":search", "debug",
                              self.repo / f".project-orchestration/tasks/{TASK}/evidence/run.json",
                              [sys.executable, "-c", REPORT])
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(self.cli("save")[0], 0)

    def remote_branches(self):
        return self.git("ls-remote", "--heads", "origin")


class GuardTests(Base):
    def holds(self):
        code, result = self.cli("push")
        self.assertEqual((code, result["pushed"]), (1, False), result)
        self.assertNotIn("refs/heads/" + BRANCH, self.remote_branches())
        return result["holds"]

    def test_finished_task_is_pushed_to_its_branch_only(self):
        self.ready()
        main = self.git("rev-parse", "origin/main")
        code, result = self.cli("push")
        self.assertEqual((code, result["holds"]), (0, []))
        self.assertIn(self.git("rev-parse", "HEAD") + "\trefs/heads/" + BRANCH, self.remote_branches())
        self.assertIn(main + "\trefs/heads/main", self.remote_branches())

    def test_dev_environment_never_pushes(self):
        self.ready()
        self.assertEqual(self.dev("push")[1]["holds"], ["environment_is_not_autonomous"])
        self.assertNotIn("refs/heads/" + BRANCH, self.remote_branches())

    def test_documented_order_at_the_end_of_a_task(self):
        self.ready()
        self.write(f"docs/ai/tasks/{TASK}/task-summary.md", "done")
        self.commit()
        self.assertIn("check_not_passing:search", self.holds())
        record = f".project-orchestration/tasks/{TASK}/evidence/final.json"
        evidence.run(self.repo, ["search/src"], ["build/t.xml"], ["ATest#back"], ":search", "debug",
                     self.repo / record, [sys.executable, "-c", REPORT])
        checks = self.session()["fast_checks"]
        checks["search"]["record"] = record
        self.session(fast_checks=checks)
        self.assertEqual(self.cli("save")[0], 0)
        self.assertEqual(self.cli("push")[1]["holds"], [])

    def test_session_state_that_needs_a_human(self):
        self.ready()
        for change, hold in (({"run_mode": "dev"}, "task_is_not_autonomous"),
                             ({"workflow_mode": "standard"}, "only_fast_tasks_are_pushed"),
                             ({"approval_source": "scope_confirmation"}, "jira_acceptance_criteria_required"),
                             ({"failed_fix_rounds": {"crash": 2}}, "fix_limit_reached"),
                             ({"fix_round_limit": 9, "fix_round_limit_source": "human: x"}, "raised_fix_limit_needs_a_dev"),
                             ({"requirements_approved": False}, "requirements_approval_required"),
                             ({"fast_checks": None}, "fast_checks_not_recorded")):
            with self.subTest(hold=hold):
                original = self.session()
                self.session(**change)
                holds = self.holds()
                self.assertIn(hold, holds)
                self.assertIn("state_not_saved", holds)
                self.session(**original)

    def test_code_changed_after_the_test_is_held(self):
        self.ready()
        self.write(SOURCE, "newer")
        self.assertIn("uncommitted_changes", self.holds())
        self.commit()
        self.assertIn("check_not_passing:search", self.holds())

    def test_change_outside_the_tested_scope_is_held(self):
        self.write("other/src/main/B.kt", "x")
        self.ready()
        holds = self.holds()
        self.assertIn("more_than_one_module", holds)
        self.assertIn("changed_file_not_covered_by_a_check:other/src/main/B.kt", holds)

    def test_task_cannot_widen_its_own_policy(self):
        self.write(".aao/autonomous.json", json.dumps({**POLICY, "protected_paths": []}))
        self.write("search/src/main/BillingClient.kt", "x")
        self.ready()
        holds = self.holds()
        self.assertIn("protected_path:.aao/autonomous.json", holds)
        self.assertIn("protected_path:search/src/main/BillingClient.kt", holds)

    def test_disabled_policy_blocks_push(self):
        self.ready()
        other = self.clone("lead")
        self.write(".aao/autonomous.json", json.dumps({**POLICY, "enabled": False}), other)
        self.git("commit", "-qam", "off", repo=other)
        self.git("push", "-q", "origin", "HEAD:main", repo=other)
        self.assertEqual(self.holds(), ["autonomous_mode_disabled"])

    def test_human_commit_on_the_work_branch_is_not_overwritten(self):
        self.ready()
        other = self.clone("lead")
        self.git("checkout", "-qb", BRANCH, repo=other)
        self.git("commit", "-q", "--allow-empty", "-m", "human", repo=other)
        self.git("push", "-q", "origin", BRANCH, repo=other)
        self.assertEqual(self.cli("push")[0], 2)
        self.assertIn(self.git("rev-parse", "HEAD", repo=other) + "\trefs/heads/" + BRANCH, self.remote_branches())


class StateTests(Base):
    def test_unfinished_work_survives_a_lost_machine(self):
        self.write(SOURCE, "committed")
        self.commit()
        self.write(SOURCE, "half done")
        self.write(TEST, "untracked")
        self.session(stage_status="in_progress", failed_fix_rounds={"crash": 1})
        self.write(f".project-orchestration/tasks/{TASK}/evidence/red-{TASK}.txt", "RED")
        self.write(f".project-orchestration/tasks/{TASK}/evidence/run.log", "log")
        status = self.git("status", "--porcelain")
        code, saved = self.cli("save")
        self.assertEqual((code, saved["omitted"], saved["unfinished_edits"]), (0, ["evidence/run.log"], True))
        self.assertEqual(self.git("status", "--porcelain"), status)

        fresh = self.clone("fresh")
        code, result = self.cli("restore", repo=fresh)
        self.assertEqual(code, 0, result)
        self.assertEqual(self.git("branch", "--show-current", repo=fresh), BRANCH)
        self.assertEqual(self.git("rev-parse", "HEAD", repo=fresh), self.git("rev-parse", "HEAD"))
        self.assertEqual((fresh / SOURCE).read_text(), "half done")
        self.assertEqual((fresh / TEST).read_text(), "untracked")
        restored = json.loads((fresh / f".project-orchestration/tasks/{TASK}/session.json").read_text())
        self.assertEqual(restored["failed_fix_rounds"], {"crash": 1})
        self.assertEqual(self.cli("save", repo=fresh)[0], 0)

    def test_state_branch_tree_has_no_product_code_or_workflows(self):
        self.ready()
        names = self.git("ls-tree", "-r", "--name-only", auto_state.local_ref(TASK)).split()
        self.assertTrue(all(n == "manifest.json" or n.startswith("task/") for n in names), names)

    def test_dev_take_over_stops_the_agent(self):
        self.ready()
        dev = self.clone("dev")
        self.assertEqual(self.dev("restore", repo=dev)[0], 0)
        self.assertEqual(self.cli("take-over", "--by", "agent", repo=dev)[0], 2)
        self.assertEqual(self.dev("take-over", "--by", "dev-a", repo=dev)[1]["run_mode"], "dev")
        self.assertEqual(self.dev("save", repo=dev)[0], 0)
        self.assertIn("moved", self.cli("save")[1]["error"])
        self.assertIn("state_moved_elsewhere", self.cli("push")[1]["holds"])
        self.assertEqual(self.cli("restore")[0], 0)
        self.assertIn("Dev owns", self.cli("save")[1]["error"])
        self.assertIn("task_is_not_autonomous", self.cli("push")[1]["holds"])

    def test_files_hidden_from_git_are_not_published(self):
        self.session()
        for flag in ("--skip-worktree", "--assume-unchanged"):
            with self.subTest(flag=flag):
                self.git("update-index", flag, SOURCE)
                self.write(SOURCE, "LOCAL-ONLY")
                code, result = self.cli("save")
                self.assertEqual((code, result["hidden_edits_not_saved"], result["unfinished_edits"]), (0, [SOURCE], False))
                self.git("update-index", flag.replace("--", "--no-"), SOURCE)
                self.git("checkout", "--", SOURCE)

    def test_force_added_and_deleted_files_survive(self):
        self.session()
        self.write("build/keep.txt", "keep")
        self.git("add", "-f", "build/keep.txt")
        self.write(":odd name.kt", "odd")
        (self.repo / SOURCE).unlink()
        self.assertEqual(self.cli("save")[0], 0)
        fresh = self.clone("fresh")
        self.assertEqual(self.cli("restore", repo=fresh)[0], 0)
        self.assertEqual((fresh / "build/keep.txt").read_text(), "keep")
        self.assertEqual((fresh / ":odd name.kt").read_text(), "odd")
        self.assertFalse((fresh / SOURCE).exists())

    def test_nested_repository_and_merge_are_refused_not_lost(self):
        self.session()
        nested = self.repo / "nested"
        subprocess.run(["git", "init", "-q", str(nested)], check=True)
        self.git("commit", "-q", "--allow-empty", "-m", "n", repo=nested)
        self.assertIn("nested repository", self.cli("save")[1]["error"])
        shutil.rmtree(nested)
        (self.repo / ".git/MERGE_HEAD").write_text(self.git("rev-parse", "HEAD") + "\n")
        self.assertIn("merge", self.cli("save")[1]["error"])

    def test_dirty_submodule_is_refused(self):
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(self.root / "remote"), "lib")
        self.commit()
        self.git("push", "-q", "origin", "HEAD:main")
        self.session()
        self.assertEqual(self.cli("save")[0], 0)
        (self.repo / "lib" / SOURCE).write_text("edit")
        self.assertIn("submodule", self.cli("save")[1]["error"])

    def test_restore_keeps_unsaved_notes_and_ignored_files(self):
        note = f".project-orchestration/tasks/{TASK}/notes.md"
        self.session()
        self.write(note, "saved")
        self.cli("save")
        self.write(note, "edited later")
        self.assertIn("notes.md", self.cli("restore")[1]["error"])
        self.assertEqual((self.repo / note).read_text(), "edited later")
        self.write(note, "saved")
        self.assertEqual(self.cli("restore")[0], 0)

        self.write("local.cfg", "agent")
        self.cli("save")
        fresh = self.clone("fresh")
        (fresh / ".git/info/exclude").write_text("local.cfg\n")
        self.write("local.cfg", "DEV PRIVATE", fresh)
        self.assertIn("local.cfg", self.cli("restore", repo=fresh)[1]["error"])
        self.assertEqual((fresh / "local.cfg").read_text(), "DEV PRIVATE")

    def test_restore_does_not_move_an_unrelated_branch(self):
        self.git("checkout", "-qb", "release")
        self.session(branch="release")
        self.write(SOURCE, "agent")
        self.commit()
        self.cli("save")
        fresh = self.clone("fresh")
        self.git("branch", "release", repo=fresh)
        before = self.git("rev-parse", "release", repo=fresh)
        self.assertIn("release", self.cli("restore", repo=fresh)[1]["error"])
        self.assertEqual(self.git("rev-parse", "release", repo=fresh), before)

    def test_lost_push_confirmation_does_not_lock_the_task(self):
        self.session()
        real = auto_state.git

        def crash(repo, *args, **kwargs):
            if args[:2] == ("update-ref", auto_state.local_ref(TASK)):
                raise auto_policy.PolicyError("killed")
            return real(repo, *args, **kwargs)
        with mock.patch.object(auto_state, "git", crash):
            self.assertEqual(self.cli("save")[0], 2)
        self.session(blocker="later")
        self.assertEqual(self.cli("save")[0], 0)

    def test_second_agent_cannot_start_the_same_task(self):
        self.ready()
        second = self.clone("second")
        self.git("checkout", "-qb", BRANCH, repo=second)
        self.session(second)
        self.assertEqual(self.cli("save", repo=second)[0], 2)

    def test_restore_never_discards_local_work(self):
        self.ready()
        self.write(SOURCE, "local edit")
        self.assertIn("uncommitted", self.cli("restore")[1]["error"])
        self.git("checkout", "-q", "--", ".")
        self.session(blocker="unsaved")
        self.assertIn("never saved", self.cli("restore")[1]["error"])
        fresh = self.clone("fresh")
        self.git("checkout", "-qb", BRANCH, repo=fresh)
        self.git("commit", "-q", "--allow-empty", "-m", "mine", repo=fresh)
        self.assertIn("reconcile", self.cli("restore", repo=fresh)[1]["error"])

    def test_secrets_are_never_published(self):
        self.session()
        before = self.remote_branches()
        token = "ghp_" + "a" * 36
        note = f".project-orchestration/tasks/{TASK}/note.txt"
        self.write(note, token)
        self.assertIn("secret", self.cli("save")[1]["error"])
        (self.repo / note).unlink()
        self.write(SOURCE, token)
        self.commit()
        self.write(SOURCE, "removed again")
        self.commit()
        self.assertIn("secret_text_in_commits", self.cli("save")[1]["error"])
        self.git("reset", "-q", "--hard", "origin/main")
        self.write("release.jks", "x")
        self.assertIn("secret_file:release.jks", self.cli("save")[1]["error"])
        self.assertEqual(self.remote_branches(), before)

    def test_task_id_cannot_leave_the_task_directory(self):
        for task in ("../x", "a/b", "-x", "a..b", "x.lock"):
            self.assertEqual(self.cli("save", task=task) [0] if task != "-x" else 2, 2)
            with self.assertRaises(auto_policy.PolicyError):
                auto_state.task_dir(task)


class QuestionTests(Base):
    def test_question_blocks_then_answer_resumes_at_the_same_point(self):
        self.ready()
        self.assertEqual(self.cli("ask", "--text", "Keep the query?")[1]["stage_status"], "blocked")
        self.assertEqual(self.cli("ask", "--text", "Another?")[0], 2)
        self.assertIn("question_open", self.cli("push")[1]["holds"])
        self.assertEqual(self.cli("sent", "--ref", "https://chat.example/p1")[1]["open_question"]["asked_ref"],
                         "https://chat.example/p1")
        code, result = self.cli("answer", "--question", "Q1", "--by", "dev-a", "--text", "Yes", "--ref", "https://chat.example/p2")
        self.assertEqual((code, result["stage_status"], result["open_question"]), (0, "complete", None))
        self.assertEqual(self.cli("save")[0], 0)
        self.assertEqual(self.cli("push")[0], 0)

    def test_chat_is_not_an_approval(self):
        self.session()
        self.cli("ask", "--kind", "approval", "--text", "Approve?")
        reply = ("answer", "--question", "Q1", "--by", "lead", "--text", "ok", "--ref")
        self.assertEqual(self.cli(*reply, "https://chat.example/p2")[0], 2)
        self.assertEqual(self.cli(*reply, "https://team.example/browse/")[0], 2)
        self.assertEqual(self.cli(*reply, "https://team.example/browse/APP-42?focusedCommentId=1")[0], 0)

    def test_scope_change_reopens_approval(self):
        self.ready()
        self.cli("ask", "--text", "Also clear history?")
        reply = ("answer", "--question", "Q1", "--by", "po", "--text", "Yes", "--changes-scope", "--ref")
        code, result = self.cli(*reply, "https://chat.example/p")
        self.assertEqual(code, 2)
        self.assertIn("chat does not count", result["error"])
        self.assertIn("question_open", self.cli("push")[1]["holds"])
        self.assertEqual(self.cli(*reply, "https://team.example/browse/APP-42?focusedCommentId=2")[0], 0)
        self.cli("save")
        holds = self.cli("push")[1]["holds"]
        self.assertIn("jira_acceptance_criteria_required", holds)
        self.assertIn("requirements_approval_required", holds)

    def test_reply_closes_only_the_question_it_names(self):
        self.session()
        reply = ("answer", "--by", "po", "--text", "Yes", "--ref", "https://chat.example/p", "--question")
        self.cli("ask", "--text", "A?")
        self.assertEqual(self.cli(*reply[:-1])[0], 2)
        self.assertEqual(self.cli(*reply, "Q1")[0], 0)
        self.cli("ask", "--text", "B?")
        for late in ("Q1", "Q9"):
            code, result = self.cli(*reply, late)
            self.assertEqual(code, 2)
            self.assertIn("Q2", result["error"])
        path = self.repo / f".project-orchestration/tasks/{TASK}/session.json"
        self.assertEqual([q["status"] for q in json.loads(path.read_text())["questions"]], ["answered", "open"])

    def test_mode_needs_operator_and_repo(self):
        self.assertEqual(self.dev("mode", task=None)[1], {"run_mode": "dev"})
        with mock.patch.dict(os.environ, {"AAO_RUN_MODE": "auto"}):
            self.assertEqual(self.cli("mode", task=None)[1], {"run_mode": "auto"})
        for policy in (None, {**POLICY, "enabled": False}):
            self.assertEqual(auto_run.run_mode(policy, {}), "dev")
            with self.assertRaises(auto_policy.PolicyError):
                auto_run.run_mode(policy, {"AAO_RUN_MODE": "auto"})


class PolicyTests(Base):
    def ci(self, branch=BRANCH, head="HEAD"):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = auto_policy.main(["--repo", str(self.repo), "--base", "origin/main", "--head", head, f"--branch={branch}"])
        return code, json.loads(out.getvalue() or err.getvalue())

    def test_ci_allows_a_small_change_and_ignores_dev_branches(self):
        self.write(SOURCE, "new")
        self.write(TEST, "t")
        self.write(f"docs/ai/tasks/{TASK}/task-summary.md", "s")
        self.commit()
        self.assertEqual(self.ci(), (0, {"schema": "aao-autonomous-diff/1", "applies": True, "holds": []}))
        self.write("build.gradle.kts", "x")
        self.commit()
        self.assertEqual(self.ci("feature/dev")[0], 0)
        self.assertEqual(self.ci()[0], 1)
        self.assertIn("state_branch_is_never_merged", self.ci("claude/aao-state/APP-42")[1]["holds"])

    def test_risky_paths_and_shapes(self):
        for path, hold in (("app/build.gradle.kts", "protected_path:"), (".github/workflows/x.yml", "protected_path:"),
                           ("app/src/main/AndroidManifest.xml", "protected_path:"),
                           ("search/src/main/AuthRepo.kt", "protected_path:"), ("README.md", "outside_module_source:"),
                           ("docs/ai/review-checklist.md", "outside_module_source:")):
            with self.subTest(path=path):
                self.git("reset", "-q", "--hard", "origin/main")
                self.write(path, "x")
                self.commit()
                self.assertIn(hold + path, self.ci()[1]["holds"])
        self.git("reset", "-q", "--hard", "origin/main")
        os.symlink("/etc", self.repo / "search/src/main/link")
        self.commit()
        self.assertIn("symlink_or_submodule:search/src/main/link", self.ci()[1]["holds"])

    def test_merging_the_base_does_not_hold_but_a_secret_in_the_merge_does(self):
        self.git("checkout", "-qb", "main-work", "origin/main")
        self.write("cert/test.pem", "fixture")
        self.commit()
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("checkout", "-q", BRANCH)
        self.write(SOURCE, "new")
        self.commit()
        self.git("merge", "-q", "--no-commit", "--no-ff", "origin/main")
        self.git("commit", "-qm", "merge")
        self.assertEqual(self.ci(), (0, {"schema": "aao-autonomous-diff/1", "applies": True, "holds": []}))
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.git("merge", "-q", "--no-commit", "--no-ff", "origin/main")
        self.write(TEST, "ghp_" + "a" * 36)
        self.git("add", "-A")
        self.git("commit", "-qm", "merge")
        self.write(TEST, "clean")
        self.commit()
        self.assertIn("secret_text_in_commits", self.ci()[1]["holds"])

    def test_disabled_policy_leaves_every_branch_alone(self):
        self.write(".aao/autonomous.json", json.dumps({**POLICY, "enabled": False}))
        self.commit()
        self.git("push", "-q", "origin", "HEAD:main")
        self.write("build.gradle.kts", "x")
        self.commit()
        self.assertFalse(self.ci()[1]["applies"])

    def test_moving_a_protected_file_is_held(self):
        self.git("checkout", "-q", "main") if self.git("branch", "--list", "main") else self.git("checkout", "-qb", "main")
        self.write("search/src/main/PaywallView.kt", "body")
        self.commit()
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("checkout", "-qb", "claude/aao/move")
        self.git("mv", "search/src/main/PaywallView.kt", "search/src/main/Plain.kt")
        self.commit()
        self.assertIn("protected_path:search/src/main/PaywallView.kt", self.ci()[1]["holds"])

    def test_invalid_policy_stops(self):
        for change in ({"max_files": 3}, {"max_files": True}, {"enabled": "yes"}, {"work_branch_prefix": ""},
                       {"extra": 1}, {"approval_url_prefixes": ["https://chat.example"]},
                       {"work_branch_prefix": "claude/aao-state/"}):
            with self.subTest(change=change), self.assertRaises(auto_policy.PolicyError):
                auto_policy.validate({**POLICY, **change})
        self.assertEqual(self.ci(head="missing")[0], 2)

    def test_shipped_template_is_valid_and_off(self):
        shipped = json.loads((ROOT / "templates/autonomous/autonomous.json").read_text())
        self.assertFalse(auto_policy.validate(shipped)["enabled"])


if __name__ == "__main__":
    unittest.main()
