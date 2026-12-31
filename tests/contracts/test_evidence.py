"""Real subprocess, Git, source changes and JUnit evidence regressions."""
import json
import os
from pathlib import Path
import subprocess
import signal
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import evidence


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.source = self.repo / "src"
        self.source.mkdir()
        (self.source / "Search.kt").write_text("original")
        for args in (("init", "-q"), ("add", "src"),
                     ("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "base")):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)
        self.report = self.repo / "build/results.xml"
        self.record = self.repo / "evidence/run.json"
        self.test_id = "SearchTest#backKeepsQuery"

    def xml(self, child="", name="backKeepsQuery"):
        return '<testsuite><testcase classname="SearchTest" name="' + name + '">' + child + '</testcase></testsuite>'

    def run_check(self, xml=None, extra="", exit_code=0):
        xml = self.xml() if xml is None else xml
        script = "from pathlib import Path; p=Path('build/results.xml'); p.parent.mkdir(exist_ok=True); p.write_text(" + repr(xml) + "); " + extra + "\nraise SystemExit(" + str(exit_code) + ")"
        return evidence.run(self.repo, ["src"], ["build/results.xml"], [self.test_id],
                            ":feature-search", "debug", self.record,
                            [sys.executable, "-c", script], timeout=10)

    def verify(self, **kwargs):
        return evidence.verify(self.repo, self.record, kwargs.get("expected", [self.test_id]),
                               kwargs.get("module", ":feature-search"), kwargs.get("variant", "debug"))

    def test_run_and_verify_pass(self):
        self.assertEqual(self.run_check()["status"], "PASS")
        before = self.record.read_bytes()
        self.assertEqual(self.verify()["status"], "PASS")
        self.assertEqual(self.record.read_bytes(), before)

    def test_uncommitted_change_without_head_change_is_stale(self):
        self.run_check()
        head = evidence.head(self.repo)
        (self.source / "Search.kt").write_text("modified")
        result = self.verify()
        self.assertEqual(head, evidence.head(self.repo))
        self.assertEqual(result["status"], "NOT_RUN")
        self.assertEqual(result["freshness"], "stale")

    def test_new_untracked_or_deleted_source_is_stale(self):
        self.run_check()
        f = self.source / "new.kt"
        f.write_text("new")
        self.assertEqual(self.verify()["freshness"], "stale")
        f.unlink()
        (self.source / "Search.kt").unlink()
        self.assertEqual(self.verify()["freshness"], "stale")

    def test_source_changed_during_command_cannot_pass(self):
        r = self.run_check(extra="Path('src/Search.kt').write_text('changed');")
        self.assertEqual(r["status"], "NOT_RUN")
        self.assertEqual(self.verify()["status"], "NOT_RUN")

    def test_exit_zero_missing_target_is_not_pass(self):
        self.assertEqual(self.run_check(xml=self.xml(name="different"))["status"], "NOT_RUN")

    def test_skip_failure_error_and_duplicate_results(self):
        for child, expected in (("<skipped/>", "NOT_RUN"), ("<failure/>", "FAIL"), ("<error/>", "FAIL")):
            with self.subTest(child=child):
                self.record = self.repo / ("evidence/run" + str(len(list(self.repo.glob('evidence/*.json')))) + ".json")
                r = self.run_check(xml=self.xml(child))
                self.assertEqual(r["status"], expected)
        self.record = self.repo / "evidence/duplicate.json"
        xml = '<testsuite><testcase classname="SearchTest" name="backKeepsQuery"/><testcase classname="SearchTest" name="backKeepsQuery"><failure/></testcase></testsuite>'
        self.assertEqual(self.run_check(xml=xml)["status"], "FAIL")

    def test_nonzero_exit_even_with_green_report_fails(self):
        self.assertEqual(self.run_check(exit_code=1)["status"], "FAIL")

    def test_unchanged_previous_report_does_not_prove_run(self):
        self.report.parent.mkdir()
        self.report.write_text(self.xml())
        r = evidence.run(self.repo, ["src"], ["build/results.xml"], [self.test_id],
                         ":feature-search", "debug", self.record, [sys.executable, "-c", "pass"], timeout=10)
        self.assertEqual(r["status"], "BLOCKED")

    def test_wrong_module_variant_or_expected_test(self):
        self.run_check()
        for kw in ({"module": ":other"}, {"variant": "release"}, {"expected": ["Other#test"]}):
            self.assertEqual(self.verify(**kw)["status"], "NOT_RUN")

    def test_tampered_report_or_record_claim_cannot_pass(self):
        self.run_check()
        data = json.loads(self.record.read_text())
        data["result"] = {"status": "PASS"}
        self.record.write_text(json.dumps(data))
        self.report.write_text(self.xml("<failure/>"))
        self.assertNotEqual(self.verify()["status"], "PASS")

    def test_missing_report_or_bad_xml_blocks(self):
        for content in ("not xml", '<!DOCTYPE foo [<!ENTITY e "x">]><testsuite/>'):
            self.record = self.repo / ("evidence/bad" + str(len(list(self.repo.glob('evidence/*.json')))) + ".json")
            self.assertEqual(self.run_check(xml=content)["status"], "BLOCKED")

    def test_declared_record_status_is_not_trusted(self):
        self.run_check(xml=self.xml("<failure/>"))
        d = json.loads(self.record.read_text())
        d["result"]["status"] = "PASS"
        self.record.write_text(json.dumps(d))
        self.assertEqual(self.verify()["status"], "FAIL")

    def test_boundary_and_output_overlap_rejected(self):
        for scope in (["../outside"], ["."], ["build"], ["missing"]):
            with self.subTest(scope=scope), self.assertRaises(evidence.EvidenceError):
                evidence.run(self.repo, scope, ["build/results.xml"], [self.test_id],
                             ":feature-search", "debug", self.record, [sys.executable, "-c", "pass"])

    def test_symlinks_in_source_are_rejected(self):
        (self.source / "link").symlink_to(self.source / "Search.kt")
        with self.assertRaises(evidence.EvidenceError):
            self.run_check()

    def test_command_not_found_and_timeout_are_blocked(self):
        for command in (["/does-not-exist/aao-command"], [sys.executable, "-c", "import time; time.sleep(10)"]):
            self.record = self.repo / ("evidence/blocked" + str(len(list(self.repo.glob('evidence/*.json')))) + ".json")
            r = evidence.run(self.repo, ["src"], ["build/results.xml"], [self.test_id],
                             ":feature-search", "debug", self.record, command, timeout=0.1)
            self.assertEqual(r["status"], "BLOCKED")

    def test_never_overwrite_attempt(self):
        self.run_check()
        with self.assertRaises(evidence.EvidenceError):
            self.run_check()

    def test_missing_required_attachment_cannot_pass(self):
        script = "from pathlib import Path; Path('build').mkdir(); Path('build/test.xml').write_text(" + repr(self.xml()) + ")"
        r = evidence.run(self.repo,['src'],['build/test.xml'],[self.test_id],':feature-search','debug',self.record,
                         [sys.executable,'-c',script],attachments=['evidence/context.json'])
        self.assertEqual(r['status'],'BLOCKED')
        self.assertIn('attachment_missing_or_changed',r['reasons'])

    def test_attachment_cannot_overlap_input(self):
        with self.assertRaises(ValueError):
            evidence.run(self.repo,['src'],['build/test.xml'],[self.test_id],':feature-search','debug',self.record,
                         [sys.executable,'-c','pass'],attachments=['src/A.json'])

    def test_log_tampering_or_missing_log_blocks(self):
        self.run_check()
        log = self.record.with_suffix('.log')
        log.write_text('modified')
        self.assertEqual(self.verify()['status'], 'BLOCKED')
        log.unlink()
        self.assertEqual(self.verify()['status'], 'BLOCKED')

    def test_report_missing_after_success_blocks(self):
        self.run_check()
        self.report.unlink()
        self.assertEqual(self.verify()['status'], 'BLOCKED')

    def test_report_over_limit_does_not_lose_attempt(self):
        script = "from pathlib import Path; Path('build').mkdir(); p=Path('build/results.xml'); f=p.open('wb'); f.truncate(33554433); f.close()"
        r = evidence.run(self.repo, ['src'], ['build/results.xml'], [self.test_id],
                         ':feature-search', 'debug', self.record, [sys.executable, '-c', script])
        self.assertEqual(r['status'], 'BLOCKED')
        self.assertTrue(self.record.exists())

    def test_head_change_invalidates_evidence(self):
        self.run_check()
        subprocess.run(['git','-C',str(self.repo),'-c','user.name=Test','-c','user.email=test@example.invalid',
                        'commit','--allow-empty','-qm','next'], check=True, capture_output=True)
        self.assertEqual(self.verify()['freshness'], 'stale')

    def test_suite_level_error_cannot_hide_behind_passed_case(self):
        xml = '<testsuites errors="1">' + self.xml() + '</testsuites>'
        self.assertEqual(self.run_check(xml=xml)['status'], 'FAIL')

    def test_direct_suite_error_and_disabled_case(self):
        xml = '<testsuite><testcase classname="SearchTest" name="backKeepsQuery"/><error/></testsuite>'
        self.assertEqual(self.run_check(xml=xml)['status'], 'FAIL')
        self.record = self.repo / 'evidence/disabled.json'
        xml = '<testsuite><testcase classname="SearchTest" name="backKeepsQuery" status="notrun"/></testsuite>'
        self.assertEqual(self.run_check(xml=xml)['status'], 'NOT_RUN')

    def test_multiple_reports_and_other_failure(self):
        script = "from pathlib import Path; Path('build').mkdir(); Path('build/a.xml').write_text(" + repr(self.xml()) + "); Path('build/b.xml').write_text('<testsuite><testcase classname=\"Other\" name=\"regression\"><failure/></testcase></testsuite>')"
        r = evidence.run(self.repo, ['src'], ['build/a.xml','build/b.xml'], [self.test_id],
                         ':feature-search', 'debug', self.record, [sys.executable,'-c',script])
        self.assertEqual(r['status'], 'FAIL')
        self.assertIn('Other#regression', r['failed_tests'])

    def test_unknown_schema_or_malformed_record(self):
        self.run_check()
        original = json.loads(self.record.read_text())
        for key, value in (('schema','unknown'), ('inputs',[]), ('process',{}), ('log',[])):
            d = dict(original)
            d[key] = value
            self.record.write_text(json.dumps(d))
            with self.subTest(key=key), self.assertRaises(evidence.EvidenceError):
                self.verify()

    def test_cli_run_verify_exit_codes_and_read_only_verify(self):
        command = [sys.executable, str(ROOT / 'scripts/evidence.py')]
        common = ['--repo',str(self.repo),'--record',str(self.record),
                  '--module',':feature-search','--variant','debug','--expect',self.test_id]
        script = "from pathlib import Path; Path('build').mkdir(); Path('build/results.xml').write_text(" + repr(self.xml()) + ")"
        r = subprocess.run(command + ['run'] + common + ['--input','src','--report','build/results.xml',
                           '--',sys.executable,'-c',script], text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        before = self.record.read_bytes()
        r = subprocess.run(command + ['verify'] + common, text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(before, self.record.read_bytes())
        (self.source/'Search.kt').write_text('new')
        r = subprocess.run(command + ['verify'] + common, text=True, capture_output=True)
        self.assertEqual(r.returncode, 1)
        self.record.write_text('{}')
        r = subprocess.run(command + ['verify'] + common, text=True, capture_output=True)
        self.assertEqual(r.returncode, 2)

    @unittest.skipUnless(os.name == 'posix', 'POSIX signal handling')
    def test_interrupt_records_blocker_and_stops_command(self):
        command = [sys.executable, str(ROOT/'scripts/evidence.py'), 'run', '--repo', str(self.repo),
                   '--record', str(self.record), '--module', ':feature-search', '--variant', 'debug',
                   '--expect', self.test_id, '--input', 'src', '--report', 'build/results.xml', '--',
                   sys.executable, '-c', "import time; print('ready',flush=True); time.sleep(20)"]
        # A background shell job starts with SIGINT ignored, and children inherit that.
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        try:
            log = self.record.with_suffix('.log')
            deadline = time.monotonic()+5
            while time.monotonic() < deadline:
                if log.exists() and 'ready' in log.read_text():
                    break
                time.sleep(0.02)
            else:
                self.fail('child did not start')
            process.send_signal(signal.SIGINT)
            stdout, stderr = process.communicate(timeout=5)
            self.assertEqual(process.returncode, 1, stderr)
            self.assertEqual(json.loads(stdout)['status'], 'BLOCKED')
            self.assertEqual(json.loads(self.record.read_text())['process']['interrupted'], 'command_interrupted')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


if __name__ == "__main__":
    unittest.main()
