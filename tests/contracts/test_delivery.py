"""Integration of planned checks, real captured evidence and read-only handoff."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import delivery
import evidence
import task_graph


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name).resolve()
        (self.repo/'src').mkdir()
        (self.repo/'src/app.kt').write_text('original')
        for args in (['init','-q'], ['add','src'], ['-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','base']):
            subprocess.run(['git','-C',str(self.repo),*args],check=True,capture_output=True)
        binding = {'module':':search','variant':'debug','expected':['Search#find'],'inputs':['src']}
        self.plan = {'schema':task_graph.SCHEMA,'tasks':[
            {'id':'A','ac':'AC-01','blocked_by':[],'checks':['search'],'verification':{'search':binding}},
            {'id':'B','ac':'AC-02','blocked_by':['A'],'checks':['empty'],'verification':{'empty':binding}},
        ]}
        self.session = {'workflow_mode':'standard','requirements_approved':True,'plan_approval':{'approver':'dev','approved_at':'2026-12-31','ref':'jira:42'},'code_owner':'dev','branch':'feature/search',
                        'task_graph':{'plan_digest':task_graph.digest(self.plan),'write_access':'clear','tasks':{
                            'A':{'status':'complete','evidence_refs':['evidence/A.json'],'check_records':{'search':'evidence/A.json'}}}}}

    def capture(self, fail=False, inputs=None):
        xml='<testsuite><testcase classname="Search" name="find">'+('<failure/>' if fail else '')+'</testcase></testsuite>'
        script="from pathlib import Path; Path('build').mkdir(exist_ok=True); Path('build/test.xml').write_text("+repr(xml)+")"
        return evidence.run(self.repo, inputs or ['src'], ['build/test.xml'], ['Search#find'], ':search','debug',
                            self.repo/'evidence/A.json',[sys.executable,'-c',script])

    def test_verified_parent_unlocks_one_next_task(self):
        self.capture()
        before=copy.deepcopy(self.session)
        r=delivery.inspect(self.plan,self.session,self.repo)
        self.assertEqual(r['advice']['suggested_task'],'B')
        self.assertEqual(r['verified_completed_tasks'],['A'])
        self.assertEqual(r['checks'][0]['status'],'PASS')
        self.assertEqual(r['checks'][1]['status'],'NOT_RUN')
        self.assertEqual(before,self.session)
        self.assertFalse(r['merge_ready'])

    def test_stale_complete_parent_holds_and_requires_recheck(self):
        self.capture()
        (self.repo/'src/app.kt').write_text('changed')
        r=delivery.inspect(self.plan,self.session,self.repo)
        self.assertIsNone(r['advice']['suggested_task'])
        self.assertIn('A',r['advice']['recheck_required'])
        self.assertNotIn('B',r['advice']['ready'])
        self.assertEqual(r['checks'][0]['status'],'NOT_RUN')

    def test_failed_or_missing_record_never_unlocks_child(self):
        self.capture(fail=True)
        r=delivery.inspect(self.plan,self.session,self.repo)
        self.assertEqual(r['checks'][0]['status'],'FAIL')
        self.assertIsNone(r['advice']['suggested_task'])
        (self.repo/'evidence/A.json').unlink()
        self.assertEqual(delivery.inspect(self.plan,self.session,self.repo)['checks'][0]['status'],'BLOCKED')

    def test_narrower_source_scope_cannot_pass_planned_check(self):
        self.capture(inputs=['src/app.kt'])
        r=delivery.inspect(self.plan,self.session,self.repo)
        self.assertEqual(r['checks'][0]['status'],'NOT_RUN')
        self.assertIn('requested_input_scope_mismatch',r['checks'][0]['reasons'])

    def test_pending_with_passing_record_is_never_auto_completed(self):
        self.capture()
        self.session['task_graph']['tasks']['A']['status']='pending'
        r=delivery.inspect(self.plan,self.session,self.repo)
        self.assertEqual(r['verified_completed_tasks'],[])
        self.assertEqual(r['advice']['suggested_task'],'A')

    def test_legacy_session_and_plan_keep_original_behavior(self):
        r=delivery.inspect(None,{},self.repo)
        self.assertEqual(r['advice']['decision'],'legacy_checklist')
        self.assertEqual(r['checks'],[])
        self.assertIsNone(delivery.inspect(self.plan,{},self.repo)['advice']['suggested_task'])

    def test_missing_binding_or_mapping_requires_review(self):
        del self.plan['tasks'][0]['verification']
        self.session['task_graph']['plan_digest']=task_graph.digest(self.plan)
        r=delivery.inspect(self.plan,self.session,self.repo)
        self.assertEqual(r['checks'][0]['status'],'NOT_RUN')
        self.assertIsNone(r['advice']['suggested_task'])

    def test_approval_hold_is_preserved(self):
        self.capture()
        self.session['workflow_mode']='governed'
        del self.session['plan_approval']
        r=delivery.inspect(self.plan,self.session,self.repo)
        self.assertIn('plan_approval_required',r['advice']['hold_reasons'])

    def test_changed_plan_does_not_read_unreconciled_progress(self):
        self.session['task_graph']['tasks']=['malformed old progress']
        self.plan['tasks'][0]['ac']='Changed AC'
        r=delivery.inspect(self.plan,self.session,self.repo)
        self.assertIsNone(r['advice']['suggested_task'])
        self.assertEqual(r['checks'][0]['reasons'],['plan_progress_binding_unavailable'])

    def test_wrong_check_scope_and_outside_record_hold(self):
        self.capture()
        for mutate in ('module','path'):
            p=copy.deepcopy(self.plan); s=copy.deepcopy(self.session)
            if mutate=='module':
                p['tasks'][0]['verification']['search']['module']=':wrong'
                s['task_graph']['plan_digest']=task_graph.digest(p)
            else:
                s['task_graph']['tasks']['A']['check_records']['search']='../outside.json'
            r=delivery.inspect(p,s,self.repo)
            self.assertIsNone(r['advice']['suggested_task'])
            self.assertNotEqual(r['checks'][0]['status'],'PASS')

    def test_reopened_parent_propagates_to_completed_descendant(self):
        self.capture()
        self.session['task_graph']['tasks']['A']['status']='pending'
        self.session['task_graph']['tasks']['B']={'status':'complete','evidence_refs':['evidence/A.json'],
                                                  'check_records':{'empty':'evidence/A.json'}}
        r=delivery.inspect(self.plan,self.session,self.repo)
        self.assertIn('B',r['advice']['recheck_required'])
        self.assertNotIn('B',r['verified_completed_tasks'])

    def test_invalid_bindings_rejected(self):
        for field,value in [('expected',[]),('inputs',[]),('module',None),('variant','')]:
            p=copy.deepcopy(self.plan)
            p['tasks'][0]['verification']['search'][field]=value
            with self.subTest(field=field),self.assertRaises(task_graph.GraphError):
                task_graph.validate(p)

    def test_markdown_escapes_user_values_and_has_no_merge_claim(self):
        self.capture()
        self.plan['tasks'][0]['ac']='AC|<img src=x>\nother'
        self.session['task_graph']['plan_digest']=task_graph.digest(self.plan)
        text=delivery.render(delivery.inspect(self.plan,self.session,self.repo))
        self.assertNotIn('<img',text)
        self.assertIn('&lt;img',text)
        self.assertIn('NOT\\_RUN',text)
        self.assertIn('&#124;',text)
        self.assertNotIn('&\\#124;',text)
        self.assertIn('Independent review',text)

    def test_cli_graph_and_draft_read_only(self):
        self.capture()
        p=self.repo/'plan.json'; s=self.repo/'session.json'
        p.write_text(json.dumps(self.plan)); s.write_text(json.dumps(self.session))
        before={str(f):f.read_bytes() for f in self.repo.rglob('*') if f.is_file() and '.git' not in f.parts}
        args=['--repo',str(self.repo),'--plan',str(p),'--session',str(s)]
        r=subprocess.run([sys.executable,str(ROOT/'scripts/task_graph.py'),*args],text=True,capture_output=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads(r.stdout)['suggested_task'],'B')
        r=subprocess.run([sys.executable,str(ROOT/'scripts/delivery.py'),*args],text=True,capture_output=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn('AC-01',r.stdout)
        self.assertEqual(before,{str(f):f.read_bytes() for f in self.repo.rglob('*') if f.is_file() and '.git' not in f.parts})


if __name__=='__main__':
    unittest.main()
