"""Read-only recovery after interrupted checks, with real Git and evidence."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
import evidence
import resume
import task_graph


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo=Path(self.tmp.name).resolve()
        (self.repo/'src').mkdir()
        (self.repo/'src/A.kt').write_text('original')
        for args in (['init','-q'],['add','src'],['-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','base']):
            subprocess.run(['git','-C',str(self.repo),*args],check=True,capture_output=True)
        branch=subprocess.check_output(['git','-C',str(self.repo),'branch','--show-current']).decode().strip()
        self.plan={'schema':task_graph.SCHEMA,'tasks':[
            {'id':'A','ac':'AC-01','blocked_by':[],'checks':['search'],'verification':{'search':{
              'module':':search','variant':'debug','expected':['Search#back'],'inputs':['src']}}},
            {'id':'B','ac':'AC-02','blocked_by':['A'],'checks':['empty']}]}
        self.session={'task_id':'SEARCH-42','stage_id':'4_implementation','stage_reached':4,'stage_status':'in_progress',
                      'workflow_mode':'standard','requirements_approved':True,'plan_approval':{'approver':'dev','approved_at':'2026-12-31','ref':'jira:42'},'code_owner':'dev','branch':branch,
                      'task_graph':{'plan_digest':task_graph.digest(self.plan),'write_access':'clear','tasks':{
                        'A':{'status':'in_progress','check_records':{'search':'evidence/A.json'}}}}}

    def capture(self):
        script="from pathlib import Path; Path('build').mkdir(exist_ok=True); Path('build/test.xml').write_text('<testsuite><testcase classname=\"Search\" name=\"back\"/></testsuite>')"
        return evidence.run(self.repo,['src'],['build/test.xml'],['Search#back'],':search','debug',self.repo/'evidence/A.json',
                            [sys.executable,'-c',script])

    def test_crash_after_test_before_state_write(self):
        self.capture()
        original=copy.deepcopy(self.session)
        r=resume.inspect(self.repo,self.plan,self.session)
        self.assertEqual(r['tasks'][0]['action'],'review_completion')
        self.assertEqual(r['tasks'][0]['passing_checks'],['search'])
        self.assertEqual(self.session,original)
        self.assertFalse(r['full_stage_integrity_verified'])
        self.assertIsNone(r['advice']['suggested_task'])

    def test_candidate_record_for_missing_pointer_is_preview_only(self):
        self.capture()
        self.session['task_graph']['tasks']['A'].pop('check_records')
        r=resume.inspect(self.repo,self.plan,self.session,candidates=[['A','search','evidence/A.json']])
        self.assertEqual(r['tasks'][0]['action'],'review_completion')
        self.assertEqual(r['candidate_bindings'][0]['record'],'evidence/A.json')
        self.assertNotIn('check_records',self.session['task_graph']['tasks']['A'])

    def test_null_pointer_can_be_previewed(self):
        self.capture()
        self.session['task_graph']['tasks']['A']['check_records']['search']=None
        r=resume.inspect(self.repo,self.plan,self.session,candidates=[['A','search','evidence/A.json']])
        self.assertEqual(r['tasks'][0]['action'],'review_completion')
        self.assertIsNone(self.session['task_graph']['tasks']['A']['check_records']['search'])

    def test_unrecorded_pending_progress_not_promoted(self):
        self.capture()
        self.session['task_graph']['tasks']['A']['status']='pending'
        r=resume.inspect(self.repo,self.plan,self.session)
        self.assertEqual(r['tasks'][0]['action'],'review_unrecorded_progress')
        self.assertEqual(self.session['task_graph']['tasks']['A']['status'],'pending')

    def test_stale_test_requires_rerun(self):
        self.capture()
        (self.repo/'src/A.kt').write_text('changed')
        r=resume.inspect(self.repo,self.plan,self.session)
        self.assertEqual(r['tasks'][0]['action'],'rerun_checks')
        self.assertEqual(r['tasks'][0]['passing_checks'],[])

    def test_log_without_valid_record_is_not_recovered(self):
        self.capture()
        (self.repo/'evidence/A.json').unlink()
        r=resume.inspect(self.repo,self.plan,self.session)
        self.assertEqual(r['tasks'][0]['action'],'collect_or_diagnose_evidence')
        self.assertEqual(r['tasks'][0]['passing_checks'],[])

    def test_branch_mismatch_holds_recovery(self):
        self.session['branch']='other-branch'
        r=resume.inspect(self.repo,self.plan,self.session)
        self.assertIn('branch_mismatch',r['reconciliation_holds'])
        self.assertEqual(r['declared_branch'],'other-branch')
        self.assertIn('Recorded code owner',resume.render(r))
        self.assertEqual(r['next_action'],'reconcile_context')

    def test_detached_head_or_blocked_stage_holds(self):
        self.session['stage_status']='blocked'
        self.assertIn('stage_blocked',resume.inspect(self.repo,self.plan,self.session)['reconciliation_holds'])
        subprocess.run(['git','-C',str(self.repo),'checkout','--detach','-q'],check=True,capture_output=True)
        self.assertIn('detached_head_requires_review',resume.inspect(self.repo,self.plan,self.session)['reconciliation_holds'])

    def test_outside_or_symlink_artifacts_rejected(self):
        (self.repo/'linked').symlink_to(self.repo/'src/A.kt')
        for path in ('../outside','linked'):
            with self.subTest(path=path),self.assertRaises(ValueError):
                resume.inspect(self.repo,self.plan,self.session,artifacts=[path])

    def test_completed_task_kept_only_with_valid_evidence(self):
        self.capture()
        self.session['task_graph']['tasks']['A'].update(status='complete',evidence_refs=['evidence/A.json'])
        r=resume.inspect(self.repo,self.plan,self.session)
        self.assertEqual(r['tasks'][0]['action'],'retain_declared_completion')
        (self.repo/'src/A.kt').write_text('changed')
        r=resume.inspect(self.repo,self.plan,self.session)
        self.assertEqual(r['tasks'][0]['action'],'review_dependency_or_evidence')
        self.assertIn('completed_tasks_need_evidence_review',r['reconciliation_holds'])

    def test_missing_required_artifact_reported(self):
        r=resume.inspect(self.repo,self.plan,self.session,artifacts=['missing-handoff.md'])
        self.assertIn('required_artifacts_missing',r['reconciliation_holds'])
        self.assertEqual(r['artifacts'][0]['exists'],False)

    def test_all_requested_artifacts_do_not_imply_full_stage_integrity(self):
        r=resume.inspect(self.repo,self.plan,self.session,artifacts=['src/A.kt'])
        self.assertTrue(r['artifacts'][0]['exists'])
        self.assertFalse(r['full_stage_integrity_verified'])

    def test_stage_suffix_order_and_mismatch(self):
        self.session.update(stage_id='1.5_clarification',stage_reached=1.5)
        self.assertNotIn('stage_id_reached_mismatch',resume.inspect(self.repo,self.plan,self.session)['reconciliation_holds'])
        self.session['stage_reached']=1
        self.assertIn('stage_id_reached_mismatch',resume.inspect(self.repo,self.plan,self.session)['reconciliation_holds'])

    def test_legacy_requires_stage_reconciliation(self):
        self.session.pop('stage_id')
        r=resume.inspect(self.repo,self.plan,self.session)
        self.assertIn('legacy_stage_requires_review',r['reconciliation_holds'])
        self.assertNotIn('stage_id',self.session)

    def test_plan_without_graph_keeps_manual_recovery(self):
        r=resume.inspect(self.repo,None,self.session)
        self.assertEqual(r['advice']['decision'],'legacy_checklist')
        self.assertEqual(r['tasks'],[])
        self.assertFalse(r['full_stage_integrity_verified'])

    def test_explicit_candidates_cannot_replace_existing_binding(self):
        for candidates in ([['A','search','evidence/other.json']], [['Z','search','x.json']],
                           [['A','unknown','x.json']], [['A','search','../outside']],
                           [['A','search','evidence/A.json'],['A','search','evidence/A.json']]):
            with self.subTest(candidates=candidates),self.assertRaises(ValueError):
                resume.inspect(self.repo,self.plan,self.session,candidates=candidates)

    def test_blocker_and_multiple_writers_are_preserved(self):
        self.capture()
        self.session['task_graph']['tasks']['A'].update(status='blocked',reason='awaiting PIC')
        r=resume.inspect(self.repo,self.plan,self.session)
        self.assertEqual(r['tasks'][0]['action'],'resolve_task_blocker')
        self.session['task_graph']['tasks']['A']['status']='in_progress'
        self.session['task_graph']['tasks']['B']={'status':'in_progress'}
        self.assertIn('multiple_active_writers',resume.inspect(self.repo,self.plan,self.session)['reconciliation_holds'])

    def test_changed_graph_does_not_attach_candidate(self):
        self.plan['tasks'][0]['ac']='changed'
        self.assertIn('plan_changed_reconcile_approval_and_progress',resume.inspect(self.repo,self.plan,self.session)['reconciliation_holds'])
        with self.assertRaises(ValueError):
            resume.inspect(self.repo,self.plan,self.session,candidates=[['A','search','evidence/A.json']])

    def test_uncommitted_and_untracked_paths_are_reported(self):
        (self.repo/'src/A.kt').write_text('modified')
        (self.repo/'src/new.kt').write_text('new')
        r=resume.inspect(self.repo,self.plan,self.session)
        self.assertIn('src/A.kt',r['git']['changed_tracked'])
        self.assertIn('src/new.kt',r['git']['untracked'])

    def test_cli_handoff_is_read_only(self):
        self.capture()
        p=self.repo/'plan.json';s=self.repo/'session.json'
        p.write_text(json.dumps(self.plan));s.write_text(json.dumps(self.session))
        before={str(f):f.read_bytes() for f in self.repo.rglob('*') if f.is_file() and '.git' not in f.parts}
        command=[sys.executable,str(ROOT/'scripts/resume.py'),'--repo',str(self.repo),'--plan',str(p),'--session',str(s)]
        r=subprocess.run(command,text=True,capture_output=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn('review\\_completion',r.stdout)
        self.assertIn('full stage',r.stdout)
        r=subprocess.run(command+['--format','json'],text=True,capture_output=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads(r.stdout)['task_id'],'SEARCH-42')
        self.assertEqual(before,{str(f):f.read_bytes() for f in self.repo.rglob('*') if f.is_file() and '.git' not in f.parts})


if __name__=='__main__':
    unittest.main()
