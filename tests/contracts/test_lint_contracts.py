"""Regression tests for scripts/lint-contracts.py.

Each test copies the skill pack's linted files into a temp dir, injects one
known regression (or one allowed exception), and checks the linter's verdict.

Run:  python3 -m unittest discover -s tests/contracts -v
"""
import io
import os
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))
lint = __import__("lint-contracts")  # hyphenated module name

COPIED = ("SKILL.md", "README.md", "QUICKSTART.md", "CHANGELOG.md",
          "docs", "refs", "templates", "examples", "workflows", "scripts")


class LintFixture(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="aao-lint-")
        self.addCleanup(shutil.rmtree, self.root, True)
        for name in COPIED:
            src = os.path.join(REPO, name)
            dst = os.path.join(self.root, name)
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            elif os.path.isfile(src):
                shutil.copy2(src, dst)

    def path(self, rel):
        return os.path.join(self.root, rel)

    def read(self, rel):
        with open(self.path(rel), encoding="utf-8") as f:
            return f.read()

    def write(self, rel, content):
        os.makedirs(os.path.dirname(self.path(rel)), exist_ok=True)
        with open(self.path(rel), "w", encoding="utf-8") as f:
            f.write(content)

    def append(self, rel, line):
        self.write(rel, self.read(rel) + "\n" + line + "\n")

    def replace(self, rel, old, new):
        content = self.read(rel)
        self.assertIn(old, content, f"fixture anchor missing in {rel}")
        self.write(rel, content.replace(old, new, 1))

    def run_lint(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = lint.main(["lint-contracts", self.root])
        return code, out.getvalue()

    def assert_clean(self):
        code, out = self.run_lint()
        self.assertEqual(code, 0, out)

    def assert_flagged(self, rule_prefix, where):
        code, out = self.run_lint()
        self.assertEqual(code, 1, out)
        hits = [l for l in out.splitlines() if l.startswith(where) and rule_prefix in l]
        self.assertTrue(hits, f"expected {rule_prefix!r} at {where!r}, got:\n{out}")


class Baseline(LintFixture):
    def test_current_repo_is_clean(self):
        self.assert_clean()


class TaskGraphContractTests(LintFixture):
    def test_missing_android_adapter_pointer(self):
        self.replace("refs/android-cli-compatibility.md", "scripts/android_verify.py", "removed-adapter")
        self.assert_flagged("evidence:", "refs/android-cli-compatibility.md:")

    def test_missing_resume_integrity_boundary(self):
        self.replace("refs/stage-contracts.md", "full_stage_integrity_verified", "removed-marker")
        self.assert_flagged("evidence:", "refs/stage-contracts.md:")

    def test_missing_delivery_integration_reference(self):
        self.replace("workflows/standard.md", "`scripts/delivery.py`", "`removed-helper`")
        self.assert_flagged("evidence:", "workflows/standard.md:")

    def test_missing_evidence_contract(self):
        self.replace("refs/contracts-and-artifacts.md", "### Optional local JUnit evidence", "### Removed")
        self.assert_flagged("evidence:", "refs/contracts-and-artifacts.md:")

    def test_unknown_blocker_in_example(self):
        self.replace("examples/task-graph/implementation-plan.md", '"blocked_by": ["A"]',
                     '"blocked_by": ["MISSING"]')
        self.assert_flagged("task-graph", "examples/task-graph/implementation-plan.md:")

    def test_missing_contract(self):
        self.replace("refs/contracts-and-artifacts.md", "#### Optional task graph", "#### Removed")
        self.assert_flagged("task-graph", "refs/contracts-and-artifacts.md:")


class RetiredPathTests(LintFixture):
    def test_global_lock_path(self):
        self.append("SKILL.md", "Read `active-tasks/locks.json` at Stage -1.")
        self.assert_flagged("lock-path", "SKILL.md:")

    def test_global_board_path(self):
        self.append("refs/team-docs.md", "Append to `active-tasks/README.md`.")
        self.assert_flagged("board-path", "refs/team-docs.md:")

    def test_old_readiness_field(self):
        self.append("refs/sub-agents.md", "proceed_to_stage_0: true")
        self.assert_flagged("readiness-field", "refs/sub-agents.md:")

    def test_old_session_path(self):
        self.append("templates/preflight-report.md", "- read memory/session.json")
        self.assert_flagged("session-path", "templates/preflight-report.md:")

    def test_autonomous_mode_must_ship_disabled(self):
        path = os.path.join(self.root, "templates/autonomous/autonomous.json")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace('"enabled": false', '"enabled": true'))
        self.assert_flagged("run-mode", "templates/autonomous/autonomous.json:")

    def test_legacy_mention_is_allowed(self):
        self.append("refs/team-docs.md",
                    "If the legacy `active-tasks/locks.json` exists, migrate it.")
        self.append("refs/provisioning-preflight.md",
                    "A legacy `memory/session.json` is a resume candidate.")
        self.assert_clean()

    def test_history_files_are_not_scanned(self):
        self.append("CHANGELOG.md", "- old: read `active-tasks/locks.json`, proceed_to_stage_0")
        self.write("docs/Some-Review-2026.md",
                   "Old text: `active-tasks/README.md`, memory/session.json\n")
        self.assert_clean()


class VersionTests(LintFixture):
    def current(self):
        return re.search(r"^\s+version:\s*([0-9.]+)\s*$", self.read("SKILL.md"), re.M).group(1)

    def test_ref_header_mismatch(self):
        self.replace("refs/playbooks.md", f"_Skill version: {self.current()}", "_Skill version: 0.0.1")
        self.assert_flagged("version:", "refs/playbooks.md:")

    def test_readme_header_mismatch(self):
        self.replace("README.md", f"_Current skill version: {self.current()}_", "_Current skill version: 0.0.1_")
        self.assert_flagged("version:", "README.md:")

    def test_historical_versions_in_changelog_are_fine(self):
        self.assertIn("## v6.1.1", self.read("CHANGELOG.md"))
        self.assert_clean()

    def test_unreleased_section_does_not_count_as_version(self):
        content = self.read("CHANGELOG.md")
        if "## Unreleased" not in content:
            self.write("CHANGELOG.md",
                       content.replace("# Changelog\n", "# Changelog\n\n## Unreleased\n\n- x\n", 1))
        self.assert_clean()

    def test_changelog_ahead_of_skill_is_flagged(self):
        content = self.read("CHANGELOG.md")
        self.write("CHANGELOG.md", content.replace("# Changelog\n", "# Changelog\n\n## v99.0.0\n\n- x\n", 1))
        self.assert_flagged("version:", "CHANGELOG.md:")


class DeliveryWorkflowTests(LintFixture):
    """ADR-0002: alignment with the team Mobile AI Delivery Workflow v0.4."""

    def test_commit_default_back_to_per_task_is_flagged(self):
        self.replace("refs/contracts-and-artifacts.md", "default no_commit (the Dev commits)",
                     "default per_task")
        self.assert_flagged("delivery-workflow:", "refs/contracts-and-artifacts.md:")

    def test_jira_figma_floor_is_flagged(self):
        self.append("SKILL.md", "6. Jira ticket + Figma link both present → minimum `standard`")
        self.assert_flagged("delivery-workflow:", "SKILL.md:")

    def test_jira_figma_floor_is_flagged_in_every_spelling(self):
        for line in ("// Override priority: ADR trigger → governed | Jira+Figma → min standard",
                     "│  Triggered by: migration / ADR / Jira+Figma  │",
                     "│  Triggered by: migration / ADR / Jira + Figma  │",
                     "| Jira + Figma | → minimum `standard` |",
                     "Jira + Figma → at least `standard`",
                     "Figma + Jira -> governed"):
            with self.subTest(line):
                original = self.read("docs/FLOW.md")
                self.append("docs/FLOW.md", line)
                self.assert_flagged("delivery-workflow:", "docs/FLOW.md:")
                self.write("docs/FLOW.md", original)

    def test_jira_figma_as_a_source_is_fine(self):
        self.append("docs/FLOW.md", "Stage 0 — collect Jira + Figma + linked docs")
        self.assert_clean()

    def test_fast_planning_locks_back_at_stage_3_are_flagged(self):
        self.replace("workflows/fast.md", "`status: planning`", "`status: later`")
        self.assert_flagged("delivery-workflow:", "workflows/fast.md:")

    def test_pinned_install_tag_is_flagged(self):
        self.append("QUICKSTART.md", "python3 scripts/install_skill.py --check --ref v6.3.0")
        self.assert_flagged("install-ref:", "QUICKSTART.md:")

    def test_missing_governed_triggers_is_flagged(self):
        self.replace("SKILL.md", "### Governed triggers", "### Sensitive triggers")
        self.assert_flagged("delivery-workflow:", "SKILL.md:")

    def test_missing_no_push_rule_is_flagged(self):
        self.replace("SKILL.md", "**Never push the product repo.**", "**Push carefully.**")
        self.assert_flagged("delivery-workflow:", "SKILL.md:")

    def test_stage6_without_independent_reviewer_is_flagged(self):
        content = self.read("refs/stage-contracts.md")
        start = content.index("## Stage 6 — QA Gate")
        end = content.index("## Stage 7")
        self.write("refs/stage-contracts.md",
                   content[:start] + content[start:end].replace("Independent Reviewer", "reviewer")
                   + content[end:])
        self.assert_flagged("delivery-workflow:", "refs/stage-contracts.md:")


class BugInvestigationTests(LintFixture):
    """Every mode reaches one bug process; its hard rules cannot be dropped quietly."""

    def assert_each_is_guarded(self, pairs):
        for rel, needle in pairs:
            with self.subTest(rel=rel, needle=needle):
                original = self.read(rel)
                self.assertEqual(original.count(needle), 1, "a guarded phrase must occur once")
                self.write(rel, original.replace(needle, "removed"))
                self.assert_flagged("bug-investigation:", rel + ":")
                self.write(rel, original)

    def test_entry_points_must_link_the_process(self):
        self.assert_each_is_guarded(lint.BUG_LINKS)

    def test_hard_rules_must_stay(self):
        self.assert_each_is_guarded([(lint.BUG_DOC, rule) for rule in lint.BUG_RULES])

    def test_missing_file_is_flagged(self):
        os.remove(self.path("refs/bug-investigation.md"))
        self.assert_flagged("bug-investigation:", "refs/bug-investigation.md:")


class ModeConsistencyTests(LintFixture):
    """A rule that names an artifact FAST does not produce must say so, and
    STANDARD / GOVERNED share one recorded plan approval."""

    def drop_fast(self, rel, anchor):
        """Remove the word `fast` from the single line containing anchor."""
        lines = self.read(rel).split("\n")
        hits = [i for i, l in enumerate(lines) if anchor in l]
        self.assertEqual(len(hits), 1, f"anchor must be unique in {rel}: {anchor}")
        self.assertIn("fast", lines[hits[0]].lower())
        lines[hits[0]] = re.sub("fast", "light", lines[hits[0]], flags=re.I)
        self.write(rel, "\n".join(lines))

    def test_absolute_rules_must_scope_fast(self):
        for anchor in ("2. Human approval at Gate D", "5. Stage 7 Task Changelog", "11. Generating",
                       "12. Generating", "17. Impact closure"):
            with self.subTest(anchor=anchor):
                original = self.read("refs/compliance-policy.md")
                self.drop_fast("refs/compliance-policy.md", anchor)
                self.assert_flagged("mode-consistency:", "refs/compliance-policy.md:")
                self.write("refs/compliance-policy.md", original)

    def test_violation_list_must_scope_fast(self):
        self.drop_fast("refs/compliance-policy.md", "- Implementation begins before `implementation-plan.md`")
        self.assert_flagged("mode-consistency:", "refs/compliance-policy.md:")

    def test_integrity_check_must_scope_fast(self):
        for anchor in ("handoff.md exists and status", "implementation-plan.md has no placeholder"):
            with self.subTest(anchor=anchor):
                original = self.read("refs/contracts-and-artifacts.md")
                self.drop_fast("refs/contracts-and-artifacts.md", anchor)
                self.assert_flagged("mode-consistency:", "refs/contracts-and-artifacts.md:")
                self.write("refs/contracts-and-artifacts.md", original)

    def test_gate_e_must_scope_fast(self):
        self.drop_fast("refs/contracts-and-artifacts.md", "exists with exact files, test commands")
        self.assert_flagged("mode-consistency:", "refs/contracts-and-artifacts.md:")

    def test_stage_outputs_must_scope_fast(self):
        for anchor in ("handoff.md (generated when", "handoff.md: status set to complete"):
            with self.subTest(anchor=anchor):
                original = self.read("refs/stage-contracts.md")
                self.drop_fast("refs/stage-contracts.md", anchor)
                self.assert_flagged("mode-consistency:", "refs/stage-contracts.md:")
                self.write("refs/stage-contracts.md", original)

    def test_plan_approval_back_to_governed_only_is_flagged(self):
        self.replace("refs/stage-contracts.md", "plan_approval set when workflow_mode is standard",
                     "plan_approval set when workflow_mode is governed")
        self.assert_flagged("mode-consistency:", "refs/stage-contracts.md:")

    def test_plan_approval_section_required(self):
        self.replace("workflows/standard.md", "## Plan approval", "## Plans")
        self.assert_flagged("mode-consistency:", "workflows/standard.md:")

    def test_missing_checked_section_is_flagged(self):
        self.replace("refs/compliance-policy.md", "## 3. What can never be bypassed", "## 3. Absolute rules")
        self.assert_flagged("mode-consistency:", "refs/compliance-policy.md:")


class StageMinusOneStateTests(LintFixture):
    """Stage -1 has no task_id: its state lives in reports/preflight.md."""

    def test_task_session_output_in_stage_minus_one_contract(self):
        self.replace("refs/stage-contracts.md", "  - .project-orchestration/status.json",
                     "  - .project-orchestration/tasks/{task_id}/session.json (stage_reached: -1)\n"
                     "  - .project-orchestration/status.json")
        self.assert_flagged("stage-1-session", "refs/stage-contracts.md:")

    def test_team_docs_stage_minus_one_writes_session(self):
        self.replace("refs/team-docs.md", "7. `[C]` Read per-repo board",
                     "   - log `team_docs.x` in `session.json`.\n7. `[C]` Read per-repo board")
        self.assert_flagged("stage-1-session", "refs/team-docs.md:")

    def test_stage_minus_one_state_must_name_preflight_report(self):
        content = self.read("refs/stage-contracts.md")
        start, end = content.index("## Stage -1"), content.index("## Stage 0")
        block = content[start:end].replace(
            "persisted_to: .project-orchestration/reports/preflight.md", "persisted_to: somewhere")
        self.write("refs/stage-contracts.md", content[:start] + block + content[end:])
        self.assert_flagged("stage-1-state", "refs/stage-contracts.md:")



class StageIdTests(LintFixture):
    """AOO-008: every persisted state names its stage unambiguously."""

    def stage_section(self, header):
        content = self.read("refs/stage-contracts.md")
        start = content.index(header)
        end = content.index("\n## ", start + 1)
        return content, start, end

    def edit_section(self, header, old, new):
        content, start, end = self.stage_section(header)
        block = content[start:end]
        self.assertIn(old, block)
        self.write("refs/stage-contracts.md",
                   content[:start] + block.replace(old, new, 1) + content[end:])

    def test_missing_stage_id(self):
        self.edit_section("## Stage 2 — Requirements", '  stage_id: "2_requirements"\n', "")
        self.assert_flagged("stage-id", "refs/stage-contracts.md:")

    def test_wrong_stage_id_for_clarification(self):
        self.edit_section("## Stage 1.5", 'stage_id: "1.5_clarification"', 'stage_id: "1_discovery"')
        self.assert_flagged("stage-id", "refs/stage-contracts.md:")

    def test_clarification_back_to_stage_reached_1(self):
        self.edit_section("## Stage 1.5", "stage_reached: 1.5", "stage_reached: 1")
        self.assert_flagged("stage-id", "refs/stage-contracts.md:")

    def test_order_table_must_list_every_stage(self):
        self.replace("refs/stage-contracts.md", "| 5 | `2.5_decision_gate` | 2.5 |\n", "")
        self.assert_flagged("stage-order", "refs/stage-contracts.md:")


class RefTierTests(LintFixture):
    """AOO-015: Stage 0 only has a preliminary tier; Stage 1 finalizes it."""

    def test_final_tier_at_stage_0_is_flagged(self):
        self.replace("refs/stage-contracts.md", "  - preliminary_ref_tier",
                     "  - ref tier determined (LIGHT / MEDIUM / HEAVY / FULL)\n  - preliminary_ref_tier")
        self.assert_flagged("ref-tier", "refs/stage-contracts.md:")

    def test_stage_1_must_finalize_tier(self):
        self.replace("refs/stage-contracts.md", "  - ref_tier finalized", "  - tier maybe")
        self.assert_flagged("ref-tier", "refs/stage-contracts.md:")


class SourceModeInputTests(LintFixture):
    """AOO-014 (review): a Mode C task has no links and no local docs, so the
    Discovery input contract must name the recorded brief for C."""

    def test_stage_1_input_without_mode_c_is_flagged(self):
        content = self.read("refs/stage-contracts.md")
        start = content.index("## Stage 1 — Discovery")
        end = content.index("guard_conditions:", start)
        block = "\n".join(l for l in content[start:end].splitlines() if "task_brief" not in l)
        self.write("refs/stage-contracts.md", content[:start] + block + "\n" + content[end:])
        self.assert_flagged("source-mode-inputs", "refs/stage-contracts.md:")

    def test_stage_0_must_record_task_brief(self):
        content = self.read("refs/stage-contracts.md")
        start = content.index("## Stage 0")
        end = content.index("## Stage 1 ")
        block = "\n".join(l for l in content[start:end].splitlines() if "task_brief" not in l)
        self.write("refs/stage-contracts.md", content[:start] + block + "\n" + content[end:])
        self.assert_flagged("source-mode-inputs", "refs/stage-contracts.md:")


class SkippedStageMigrationTests(LintFixture):
    """AOO-008 (review): a skipped stage never becomes stage_id, legacy migration included."""

    def test_skip_mapped_to_skipped_stage_id_is_flagged(self):
        self.replace("refs/stage-contracts.md", "### Legacy sessions (no `stage_id`)\n",
                     "### Legacy sessions (no `stage_id`)\n\n"
                     "  - `skip-log.json` records a Stage 1.5 skip → `1.5_clarification`, complete;\n")
        self.assert_flagged("skipped-stage", "refs/stage-contracts.md:")

    def test_next_stage_rule_required(self):
        content = self.read("refs/stage-contracts.md")
        self.assertIn("**Next stage**", content)
        self.write("refs/stage-contracts.md", content.replace("**Next stage**", "**Later**", 1))
        self.assert_flagged("skipped-stage", "refs/stage-contracts.md:")


class ToolingReadinessNameTests(LintFixture):
    """PR2 review: only preflight.md carries the final ready_for_stage_0."""

    def test_same_field_name_claim_is_flagged(self):
        self.append("refs/stage-contracts.md",
                    "  - preflight.md must have ready_for_stage_0: true (same field name as `tooling-preflight.sh --json`)")
        self.assert_flagged("readiness-field", "refs/stage-contracts.md:")

    def test_tooling_auditor_must_not_emit_final_gate(self):
        self.append("refs/sub-agents.md", "ready_for_stage_0: true | false")
        self.assert_flagged("readiness-field", "refs/sub-agents.md:")


class TeamDocsReadPhaseTests(LintFixture):
    """AOO-013: Stage -1 team-docs reads must not mutate the docs checkout."""

    def inject_read_step(self, text):
        self.replace("refs/team-docs.md", "7. `[C]` Read per-repo board", text + "\n7. `[C]` Read per-repo board")

    def test_pull_rebase_in_read_phase_is_flagged(self):
        self.inject_read_step("8. `[both]` `git pull --rebase` on docs repo before reading any file.")
        self.assert_flagged("read-phase-git", "refs/team-docs.md:")

    def test_other_mutating_commands_are_flagged(self):
        for cmd in ("git -C $T checkout main", "git stash", "git -C $T reset --hard @{u}",
                    "git merge origin/main"):
            with self.subTest(cmd=cmd):
                self.setUp()
                self.inject_read_step(f"8. `[both]` run `{cmd}` first.")
                self.assert_flagged("read-phase-git", "refs/team-docs.md:")

    def test_prohibition_wording_is_allowed(self):
        self.inject_read_step("   - Never run `git pull`, `rebase`, `checkout` here.")
        self.assert_clean()

    def test_fetch_and_show_are_allowed(self):
        self.inject_read_step('8. `[both]` `git -C $T fetch --quiet` then `git -C $T show "$up:path"`.')
        self.assert_clean()

    def test_write_phase_may_rebase(self):
        content = self.read("refs/team-docs.md")
        self.assertIn("pull --rebase", content[content.index("## Writes"):])
        self.assert_clean()


class TeamDocsWriteLifecycleTests(LintFixture):
    """PR7 review: writes go begin -> write -> commit-push(paths); no raw git."""

    def inject_write(self, text):
        self.replace("refs/team-docs.md", "### Stage 3 (files locked)\n", "### Stage 3 (files locked)\n\n" + text + "\n")

    def test_raw_pull_rebase_in_writes_is_flagged(self):
        self.inject_write("- `git pull --rebase` on docs repo before writing.")
        self.assert_flagged("write-lifecycle", "refs/team-docs.md:")

    def test_raw_push_is_flagged(self):
        self.inject_write("- **`git push` docs repo after all writes complete.**")
        self.assert_flagged("write-lifecycle", "refs/team-docs.md:")

    def test_add_all_is_flagged(self):
        self.inject_write("- `git add -A` then commit.")
        self.assert_flagged("write-lifecycle", "refs/team-docs.md:")

    def test_no_upstream_must_mean_unknown(self):
        self.replace("refs/team-docs.md", "   - `sync: no_upstream` or `sync: fetch_failed` →",
                     "   - `sync: no_upstream` → read the checkout; fine.\n   - `sync: fetch_failed` →")
        self.assert_flagged("write-lifecycle", "refs/team-docs.md:")


class TddExemptionTests(LintFixture):
    """AOO-007/017: one canonical TDD exemption table; everything else points to it."""

    def test_no_exceptions_wording_is_flagged(self):
        self.append("README.md", "Every task follows this loop — no exceptions:")
        self.assert_flagged("tdd-exemption", "README.md:")

    def test_confirm_skip_only_outside_table_is_flagged(self):
        self.append("refs/contracts-and-artifacts.md", "TDD exemption (CONFIRM-SKIP only):")
        self.assert_flagged("tdd-exemption", "refs/contracts-and-artifacts.md:")

    def test_matrix_never_skippable_for_red_is_flagged(self):
        self.append("refs/compliance-policy.md",
                    "| Stage 4 Gate E.5 RED evidence per task | **MANDATORY — never skippable** | — |")
        self.assert_flagged("tdd-exemption", "refs/compliance-policy.md:")

    def test_other_never_skippable_rows_are_fine(self):
        self.assertIn("| Stage -1 Auth init | **MANDATORY — never skippable** | — |",
                      self.read("refs/compliance-policy.md"))
        self.assert_clean()

    def test_second_exemption_table_is_flagged(self):
        self.append("refs/contracts-and-artifacts.md", "### TDD exemption table\n\n| a | b |")
        self.assert_flagged("tdd-exemption", "refs/contracts-and-artifacts.md:")

    def test_skip_log_reason_must_list_every_category(self):
        self.replace("refs/compliance-policy.md", "| pure-refactor |", "|")
        self.assert_flagged("tdd-exemption", "refs/compliance-policy.md:")

    def test_tier_must_be_auto_or_confirm(self):
        content = self.read("refs/compliance-policy.md")
        start = content.index("### TDD exemption table")
        block = content[start:start + 6000].replace("| AUTO-SKIP |", "| MAYBE |", 1)
        self.write("refs/compliance-policy.md", content[:start] + block + content[start + 6000:])
        self.assert_flagged("tdd-exemption", "refs/compliance-policy.md:")


class FastPathTests(LintFixture):
    """PR8a (ADR-0001): micro folded into FAST, two-layer never-skipped list,
    one escalation trigger list, FAST approval source, light workflows/fast.md."""

    def test_micro_mode_is_flagged(self):
        self.append("refs/compliance-policy.md", "| Stage 1 note (micro mode) | AUTO-SKIP when micro |")
        self.assert_flagged("fast-path", "refs/compliance-policy.md:")

    def test_legacy_micro_mention_is_allowed(self):
        self.append("refs/stage-contracts.md", "- legacy `workflow_mode: micro` is read as `fast`.")
        self.assert_clean()

    def test_never_skipped_must_have_two_layers(self):
        self.replace("SKILL.md", "**Process gates**", "**Other gates**")
        self.assert_flagged("fast-path", "SKILL.md:")

    def test_old_depth_only_sentence_is_flagged(self):
        self.append("SKILL.md", "Micro/fast reduce artifact depth only.")
        self.assert_flagged("fast-path", "SKILL.md:")

    def test_escalation_lists_must_match(self):
        self.replace("workflows/fast.md", "- Paywall / subscription UI", "- Paywall screens")
        self.assert_flagged("fast-path", "workflows/fast.md:")

    def test_escalation_list_needs_vulcanlabs_triggers(self):
        for rel in ("SKILL.md", "workflows/fast.md"):
            self.replace(rel, "- Ads SDK / mediation\n", "")
        self.assert_flagged("fast-path", "SKILL.md:")

    def test_stage_2_records_approval_source(self):
        content = self.read("refs/stage-contracts.md")
        start = content.index("## Stage 2 — Requirements")
        end = content.index("## Stage 2.5")
        block = content[start:end].replace("approval_source", "approval_kind")
        self.write("refs/stage-contracts.md", content[:start] + block + content[end:])
        self.assert_flagged("fast-path", "refs/stage-contracts.md:")

    def test_fast_workflow_must_stay_light(self):
        self.append("workflows/fast.md", "x" * 13000)
        self.assert_flagged("fast-path", "workflows/fast.md:")

    def test_fast_workflow_links_must_exist(self):
        self.append("workflows/fast.md", "See `refs/does-not-exist.md`.")
        self.assert_flagged("fast-path", "workflows/fast.md:")


class SingleSessionSchemaTests(LintFixture):
    """The session.json schema lives only in contracts-and-artifacts."""

    def test_second_session_schema_is_flagged(self):
        self.append("refs/stage-contracts.md", "## Updated `session.json` schema\n\n```json\n{}\n```")
        self.assert_flagged("session-schema", "refs/stage-contracts.md:")


class ModelRoutingTests(LintFixture):
    """PR8b (ADR-0001 decision 5): Claude Code only, no pinned model IDs or
    versioned model names, one default tier with a GOVERNED-only step-up."""

    def test_pinned_model_id_is_flagged(self):
        self.append("SKILL.md", "Model IDs: `claude-sonnet-4-6`")
        self.assert_flagged("model-routing", "SKILL.md:")

    def test_versioned_model_name_is_flagged(self):
        self.append("refs/sub-agents.md", "Run this worker on **Haiku 4.5**.")
        self.assert_flagged("model-routing", "refs/sub-agents.md:")

    def test_multi_host_claim_is_flagged(self):
        self.append("README.md", "An instruction pack for Claude Code, Cursor, Codex and other tools.")
        self.assert_flagged("model-routing", "README.md:")

    def test_unsupported_host_note_is_allowed(self):
        self.append("README.md", "Cursor and Codex are not supported (ADR-0001).")
        self.assert_clean()

    def test_step_up_outside_governed_is_flagged(self):
        self.replace("workflows/standard.md", "| 4 Implementation | code, Android TDD | `default` |",
                     "| 4 Implementation | code, Android TDD | `deep-reasoning` |")
        self.assert_flagged("model-routing", "workflows/standard.md:")

    def test_routing_section_required(self):
        self.replace("workflows/standard.md", "## Model routing", "## Models")
        self.assert_flagged("model-routing", "workflows/standard.md:")


class ContextBudgetTests(LintFixture):
    """SKILL.md is read by every task, so it stays small; long refs are read by
    section, so every section pointer must name a real section."""

    def test_repository_is_clean(self):
        self.assert_clean()

    def test_oversized_skill_is_flagged(self):
        self.append("SKILL.md", "x" * lint.SKILL_MAX_BYTES)
        self.assert_flagged("context-budget", "SKILL.md:")

    def test_standard_workflow_is_required(self):
        os.remove(self.path("workflows/standard.md"))
        self.assert_flagged("context-budget", "workflows/standard.md:")

    def test_skill_must_route_to_standard_workflow(self):
        self.write("SKILL.md", self.read("SKILL.md").replace("workflows/standard.md", "workflows/other.md"))
        self.assert_flagged("context-budget", "SKILL.md:")

    def test_read_by_section_rule_is_required(self):
        self.replace("SKILL.md", "**Read long refs by section.**", "**Read refs.**")
        self.assert_flagged("context-budget", "SKILL.md:")

    def test_pointer_to_missing_section_is_flagged(self):
        self.append("workflows/fast.md", "See `refs/team-docs.md § No such part`.")
        self.assert_flagged("section-pointer", "workflows/fast.md:")

    def test_unquoted_pointer_to_missing_section_is_flagged(self):
        for name in ("Stage 9", "Stage Bogus", "Gate"):
            with self.subTest(name=name):
                original = self.read("workflows/fast.md")
                self.append("workflows/fast.md", f"See refs/stage-contracts.md § {name}.")
                self.assert_flagged("section-pointer", "workflows/fast.md:")
                self.write("workflows/fast.md", original)

    def test_every_team_docs_section_stays_reachable(self):
        """team-docs is never read whole, so each section needs a pointer."""
        rules = self.read("refs/team-docs.md")
        background = ("Hybrid model", "When active", "Always-on rules", "TEAM_DOCS_MODE", "Zone structure")
        for s in lint.sections(rules.splitlines()):
            if s.level == 2 and not s.title.startswith(background):
                with self.subTest(section=s.title):
                    self.assertIn("refs/team-docs.md § " + s.title.split(" (")[0], rules)

    def test_renamed_section_flags_its_pointers(self):
        self.replace("refs/contracts-and-artifacts.md", "## Evidence Gate Matrix", "## Proof table")
        self.assert_flagged("section-pointer", "workflows/fast.md:")

    def test_numbered_bold_and_path_sections_resolve(self):
        self.append("workflows/fast.md", "See `refs/team-docs.md § Push scope`, `refs/bug-investigation.md` § 6 "
                    "and `refs/contracts-and-artifacts.md § execution.md`.")
        self.assert_clean()

    def test_auto_rules_must_stay_in_autonomous_doc(self):
        self.replace("docs/autonomous-mode.md", "## Rules for the agent", "## Notes")
        self.assert_flagged("run-mode", "docs/autonomous-mode.md:")

    def test_team_rules_must_stay_in_team_docs(self):
        self.replace("refs/team-docs.md", "## Always-on rules", "## Notes")
        self.assert_flagged("section-pointer", "SKILL.md:")


class PlanningRuleTests(LintFixture):
    """A task is one checkable behaviour; its expected value never comes from the code."""

    def test_each_planning_rule_is_required(self):
        for rel, needle in lint.PLANNING_RULES:
            with self.subTest(rel=rel, needle=needle):
                original = self.read(rel)
                self.write(rel, original.replace(needle, "removed"))
                self.assert_flagged("planning:", rel + ":")
                self.write(rel, original)

    def test_task_size_in_minutes_is_flagged(self):
        self.append("refs/playbooks.md", "Each task takes 2–5 minutes of work.")
        self.assert_flagged("planning:", "refs/playbooks.md:")


class ReviewRuleTests(LintFixture):
    """Two separate verdicts; findings become checks only through their own PR."""

    def test_each_review_rule_is_required(self):
        for rel, needle in lint.REVIEW_RULES:
            with self.subTest(rel=rel, needle=needle):
                original = self.read(rel)
                self.write(rel, original.replace(needle, "removed"))
                self.assert_flagged("review:", rel + ":")
                self.write(rel, original)


if __name__ == "__main__":
    unittest.main()
