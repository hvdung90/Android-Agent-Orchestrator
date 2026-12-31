"""Android adapter orchestration using fake adb and executable Gradle wrapper."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import android_verify
import evidence
import delivery
import task_graph


class AndroidVerifyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.repo=Path(self.tmp.name).resolve()
        (self.repo/'src').mkdir(); (self.repo/'src/A.kt').write_text('original')
        self.adb=self.repo/'fake-adb'
        self.control=self.repo/'control.json'
        self.control.write_text(json.dumps({'devices':'emulator-5554 device','state':'device','task':True,'exit':0}))
        adb_script='''import json,sys
from pathlib import Path
c=json.loads((Path(__file__).parent/'control.json').read_text()); args=sys.argv[1:]
if args==['devices','-l']:
 print('List of devices attached'); print(c['devices']); raise SystemExit(c.get('adb_exit',0))
if args[-1:] == ['get-state']:
 print(c['state']); raise SystemExit(0)
if args[-2:]==['logcat','--help']:
 print('-d -v -t'); raise SystemExit(0)
if 'logcat' in args:
 print('synthetic device error'); raise SystemExit(0)
raise SystemExit(1)
'''
        self.adb.write_text('#!'+sys.executable+'\n'+adb_script); self.adb.chmod(0o755)
        wrapper='''import json,os,sys
from pathlib import Path
p=Path(__file__).parent; c=json.loads((p/'control.json').read_text())
if c.get('hang'):
 import time; time.sleep(20)
if any(a.endswith(':tasks') for a in sys.argv):
 print('connectedDebugAndroidTest - instrumentation' if c['task'] else 'otherTask - unrelated'); raise SystemExit(0)
(p/'invoked.json').write_text(json.dumps({'args':sys.argv[1:],'serial':os.environ.get('ANDROID_SERIAL')}))
(p/'build').mkdir(exist_ok=True)
(p/'build/test.xml').write_text('<testsuite><testcase classname="SearchTest" name="backKeepsQuery">'+('<failure/>' if c['exit'] else '')+'</testcase></testsuite>')
if c.get('disconnect'):
 c['state']='offline'; (p/'control.json').write_text(json.dumps(c))
raise SystemExit(c['exit'])
'''
        (self.repo/'gradlew').write_text('#!'+sys.executable+'\n'+wrapper); (self.repo/'gradlew').chmod(0o755)
        for args in (['init','-q'],['add','src','gradlew'],['-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','base']):
            subprocess.run(['git','-C',str(self.repo),*args],check=True,capture_output=True)
        self.record=self.repo/'evidence/run.json'

    def configure(self,**changes):
        data=json.loads(self.control.read_text()); data.update(changes); self.control.write_text(json.dumps(data))

    def run_adapter(self,**kwargs):
        return android_verify.run(self.repo,str(self.adb),'emulator-5554',':app','debug',
                                  ['src','gradlew'],['build/test.xml'],['SearchTest#backKeepsQuery'],
                                  self.record,timeout=15,**kwargs)

    def test_success_and_device_scope(self):
        r=self.run_adapter()
        self.assertEqual(r['status'],'PASS')
        invocation=json.loads((self.repo/'invoked.json').read_text())
        self.assertEqual(invocation['serial'],'emulator-5554')
        self.assertIn(':app:connectedDebugAndroidTest',invocation['args'])
        self.assertEqual(evidence.verify(self.repo,self.record,['SearchTest#backKeepsQuery'],':app','debug')['status'],'PASS')

    def test_missing_adb_or_no_devices_blocks_before_gradle(self):
        self.assertEqual(android_verify.probe('/missing/adb','emulator-5554')['status'],'BLOCKED')
        self.configure(devices='')
        self.assertEqual(self.run_adapter()['status'],'BLOCKED')
        self.assertFalse((self.repo/'invoked.json').exists())
        self.assertFalse(self.record.exists())

    def test_server_denial_is_not_no_device(self):
        self.configure(adb_exit=1)
        r=self.run_adapter()
        self.assertEqual(r['reason'],'adb_devices_failed')
        self.assertFalse((self.repo/'invoked.json').exists())

    def test_unauthorized_offline_or_unselected_device(self):
        for devices in ('emulator-5554 unauthorized','emulator-5554 offline','other device'):
            self.configure(devices=devices)
            self.assertEqual(self.run_adapter()['status'],'BLOCKED')
        self.assertFalse((self.repo/'invoked.json').exists())

    def test_no_implicit_device_selection(self):
        r=android_verify.probe(str(self.adb),None)
        self.assertEqual(r['reason'],'serial_required')
        self.configure(devices='emulator-5554 device\nemulator-5556 device')
        self.assertEqual(self.run_adapter()['status'],'PASS')

    def test_task_discovery_before_execution(self):
        self.configure(task=False)
        r=self.run_adapter()
        self.assertEqual(r['status'],'BLOCKED')
        self.assertEqual(r['android_context']['reason'],'gradle_task_not_discovered')
        self.assertFalse((self.repo/'invoked.json').exists())

    def test_timeout_keeps_blocked_attempt(self):
        self.configure(hang=True)
        r=android_verify.run(self.repo,str(self.adb),'emulator-5554',':app','debug',
                             ['src','gradlew'],['build/test.xml'],['SearchTest#backKeepsQuery'],
                             self.record,timeout=0.2)
        self.assertEqual(r['status'],'BLOCKED')
        self.assertTrue(self.record.exists())
        self.assertNotEqual(evidence.verify(self.repo,self.record,['SearchTest#backKeepsQuery'],':app','debug')['status'],'PASS')

    def test_missing_wrapper_blocks(self):
        (self.repo/'gradlew').unlink()
        self.assertEqual(self.run_adapter()['reason'],'executable_gradlew_missing')

    def test_postflight_disconnect_can_never_leave_pass_evidence(self):
        self.configure(disconnect=True)
        r=self.run_adapter()
        self.assertEqual(r['status'],'BLOCKED')
        self.assertNotEqual(evidence.verify(self.repo,self.record,['SearchTest#backKeepsQuery'],':app','debug')['status'],'PASS')

    def test_failure_collects_bounded_logcat(self):
        self.configure(exit=1)
        r=self.run_adapter(logcat=True)
        self.assertEqual(r['status'],'FAIL')
        self.assertEqual(r['android_context']['logcat']['status'],'captured')
        path=self.repo/r['android_context']['logcat']['path']
        self.assertIn('synthetic device error',path.read_text())

    def test_logcat_is_opt_in(self):
        self.configure(exit=1)
        r=self.run_adapter()
        self.assertEqual(r['android_context']['logcat']['status'],'not_requested')

    def test_runtime_metadata_tampering_blocks_verify(self):
        r=self.run_adapter()
        (self.repo/r['context_record']).write_text('{}')
        self.assertEqual(evidence.verify(self.repo,self.record,['SearchTest#backKeepsQuery'],':app','debug')['status'],'BLOCKED')

    def test_android_record_flows_into_delivery_review(self):
        r=self.run_adapter()
        binding={'module':':app','variant':'debug','expected':['SearchTest#backKeepsQuery'],'inputs':['src','gradlew']}
        plan={'schema':task_graph.SCHEMA,'tasks':[{'id':'A','ac':'AC-01','blocked_by':[],'checks':['ui'],
                                                'verification':{'ui':binding}}]}
        session={'workflow_mode':'standard','requirements_approved':True,'plan_approval':{'approver':'dev','approved_at':'2026-12-31','ref':'jira:42'},'code_owner':'dev','branch':'feature/search',
                 'task_graph':{'plan_digest':task_graph.digest(plan),'write_access':'clear','tasks':{
                   'A':{'status':'complete','evidence_refs':['evidence/run.json'],'check_records':{'ui':'evidence/run.json'}}}}}
        review=delivery.inspect(plan,session,self.repo)
        self.assertEqual(review['verified_completed_tasks'],['A'])
        self.assertIn(r['context_record'],review['checks'][0]['attachments'])
        self.assertIn('.android.json',delivery.render(review))

    def test_existing_attempt_or_context_not_overwritten(self):
        self.run_adapter()
        with self.assertRaises(ValueError): self.run_adapter()

    def test_invalid_module_variant_and_output_overlap(self):
        for module,variant in ((':app','../bad'),('app','debug'),(':app','')):
            with self.subTest(module=module),self.assertRaises(ValueError):
                android_verify.run(self.repo,str(self.adb),'emulator-5554',module,variant,
                                   ['src'],['build/test.xml'],['SearchTest#backKeepsQuery'],self.record)

    def test_cli_probe_is_structured(self):
        r=subprocess.run([sys.executable,str(ROOT/'scripts/android_verify.py'),'probe','--adb',str(self.adb),
                          '--serial','emulator-5554'],text=True,capture_output=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads(r.stdout)['status'],'READY')


if __name__=='__main__': unittest.main()
