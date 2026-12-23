from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'pilot'))
from six_arm import ARMS, commitment, design, summarize


class SixArm(unittest.TestCase):
    def create(self, **changes):
        options=dict(training_digests=[commitment('train')],repeats=3,seed=500,
                     basic='local/basic@1',advanced='local/advanced@1')
        options.update(changes)
        return design([{'id':'public-01','sha256':commitment('heldout'),'scoring':'objective'}],**options)
    def records(self,frozen):
        return [dict(x,status='completed',critical_pass=True,quality_pass=x['arm']!='A',
                     runtime_advanced_assistance=False) for x in frozen['manifest']['trials']]
    def test_reproducible_and_complete(self):
        plan=self.create()
        self.assertEqual(plan,self.create())
        self.assertNotEqual(plan['manifest']['trials'],self.create(seed=501)['manifest']['trials'])
        self.assertEqual({v['arm'] for v in plan['manifest']['trials']},set(ARMS))
        self.assertEqual(len(plan['manifest']['trials']),18)
    def test_data_split_and_hash(self):
        with self.assertRaises(ValueError):
            self.create(training_digests=[commitment('heldout')])
        plan=self.create(); plan['manifest']['seed']=2
        with self.assertRaisesRegex(ValueError,'manifest hash'):
            summarize(plan,[])
    def test_failures_and_unknowns_remain(self):
        f=self.create();rows=self.records(f)
        row=next(x for x in rows if x['arm']=='A')
        row.update(status='timeout',quality_pass=False)
        result=summarize(f,rows)
        self.assertEqual(result['statuses']['timeout'],1)
        self.assertEqual(result['paired_diagnostics']['objective']['descriptive_gap_closure'],1)
        self.assertIsNone(result['paired_diagnostics']['objective']['arms']['B']['metrics']['allowance_units'])
        self.assertFalse(result['release_efficacy_established'])
    def test_contamination_assistance_missing(self):
        f=self.create();rows=self.records(f)
        rows[0]['status']='contaminated'
        rows[6]['runtime_advanced_assistance']=True
        rows.pop()
        r=summarize(f,rows)
        self.assertEqual(r['paired_diagnostics']['objective']['excluded_blocks'],3)
        self.assertEqual(r['assisted_trials'],1)
        self.assertEqual(len(r['missing']),1)
    def test_changed_route_and_duplicate(self):
        f=self.create();rows=self.records(f)
        rows[0]['model']='unapproved'
        with self.assertRaises(ValueError):
            summarize(f,rows)
        rows=self.records(f);rows[0]=rows[1]
        with self.assertRaises(ValueError):
            summarize(f,rows)
