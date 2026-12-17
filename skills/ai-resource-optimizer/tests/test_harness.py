import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'pilot'))
from harness import Harness
import test_gated_score

class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'run.db'
        f=test_gated_score.GatedScore();f.setUp();self.key=f.key;self.plan=f.plan;self.rows=f.rows
        self.tasks=[{'task':'t','prompt':'Return ok'}]
    def open(self,**kw):
        return Harness(self.path,self.key,self.plan,self.tasks,max_trials=kw.get('max_trials',3))
    def execute(self,p,prompt):
        self.assertEqual(prompt,'Return ok')
        r=next(r for r in self.rows if r['arm']==p['arm'])
        return {k:v for k,v in r.items() if k not in p}
    def test_complete(self):
        with self.open() as h:
            r=h.run(self.execute,limit=3);self.assertEqual(r['evaluation']['status'],'clean_schedule_complete');self.assertIsNone(h.step(self.execute))
    def test_resume(self):
        with self.open() as h: h.step(self.execute)
        with self.open() as h: self.assertEqual(len(h.run(self.execute,limit=2)['records']),3)
    def test_limit(self):
        with self.assertRaises(ValueError): self.open(max_trials=2)
    def test_changed_prompt(self):
        with self.open(): pass
        self.tasks[0]['prompt']='changed'
        with self.assertRaises(ValueError): self.open()
    def test_changed_key(self):
        with self.open(): pass
        self.key['t'][0]['expected']='different'
        with self.assertRaises(ValueError): self.open()
    def test_interrupted(self):
        def crash(*a): raise KeyboardInterrupt()
        with self.open() as h:
            with self.assertRaises(KeyboardInterrupt): h.step(crash)
        with self.open() as h:
            self.assertEqual(h.report()['pending_indices'],[0]);self.assertRaises(RuntimeError,h.step,self.execute)
            self.assertEqual(h.report()['records'][0]['status'],'failed')
    def test_exception_redacted(self):
        def fail(*a): raise RuntimeError('secret')
        with self.open() as h:
            r=h.step(fail);self.assertEqual(r['status'],'failed');self.assertNotIn('secret',str(r))
    def test_timeout(self):
        def fail(*a): raise TimeoutError()
        with self.open() as h: self.assertEqual(h.step(fail)['status'],'timeout')
    def test_identity_override(self):
        with self.open() as h: self.assertEqual(h.step(lambda *a:{'arm':'B'})['status'],'failed')
    def test_wrong_answer(self):
        def wrong(*a): return dict(self.execute(*a),answer='wrong')
        with self.open() as h:
            r=h.run(wrong,limit=3);self.assertEqual(sum(x['passes'] for x in r['evaluation']['all_observed_descriptive']['groups']),0)
    def test_no_parallel_claim(self):
        with self.open() as h, self.open() as other:
            def callback(*a):
                self.assertRaises(RuntimeError,other.step,self.execute);return self.execute(*a)
            self.assertEqual(h.step(callback)['status'],'completed')
    def test_bad_limit(self):
        with self.open() as h: self.assertRaises(ValueError,h.run,self.execute,limit=0)
    def test_missing_task(self):
        self.tasks=[]
        with self.assertRaises(ValueError): self.open()
