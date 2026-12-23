import unittest,sys
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'pilot'))
from gated_score import evaluate
from prompt_intelligence import STAGES,METRICS

class GatedScore(unittest.TestCase):
    def setUp(self):
        self.key={'t':[{'kind':'exact','expected':'ok'}]}
        self.plan=[dict(task='t',arm=a,model='p/m',expected_route='p/m',variant='default',environment='lab',cache_regime='off',run=1,runtime_advanced=False) for a in ('A','A+','B')]
        st={s:{m:0 for m in METRICS} for s in STAGES}
        st[STAGES[0]].update(input_tokens=10,output_tokens=2,model_requests=1)
        g=dict(cache_disabled_confirmed=True,compression_off_confirmed=True,accounting_complete=True,attempts=[dict(headers={'X-Routed-Via':'p/m','X-Fallback-Attempts':'0'},http_status=200,cache_hit=False,measurement_basis='provider_reported',usage=dict(prompt_tokens=10,completion_tokens=2))])
        self.rows=[dict(p,status='completed',answer='ok',measurement_basis='provider_reported',complete_accounting=True,stages=deepcopy(st),gateway=deepcopy(g)) for p in self.plan]
    def check(self): return evaluate(self.key,self.plan,self.rows)
    def blocked(self):
        r=self.check();self.assertEqual(r['status'],'schedule_not_clean');self.assertIsNone(r['clean_matched_descriptive']);return r
    def test_clean(self):
        r=self.check();self.assertEqual(r['status'],'clean_schedule_complete');self.assertEqual(len(r['clean_matched_descriptive']['groups']),3);self.assertFalse(r['release_efficacy_established'])
    def test_missing(self): self.rows.pop();self.assertEqual(len(self.blocked()['missing_trials']),1)
    def test_switch(self): self.rows[2]['gateway']['attempts'][0]['headers']['X-Routed-Via']='p/other';self.blocked()
    def test_fallback(self): self.rows[0]['gateway']['attempts'][0]['headers']['X-Fallback-Attempts']='1';self.blocked()
    def test_cache(self): self.rows[1]['gateway']['attempts'][0]['cache_hit']=True;self.blocked()
    def test_compression(self): self.rows[1]['gateway']['attempts'][0]['headers']['X-FreeLLM-Compress']='lossless';self.blocked()
    def test_missing_evidence(self): del self.rows[0]['gateway'];self.blocked()
    def test_invalid_evidence(self): self.rows[0]['gateway']['attempts']=[];self.blocked()
    def test_unknown_usage(self): self.rows[0]['measurement_basis']='estimated';self.blocked()
    def test_mismatch_tokens(self): self.rows[0]['stages'][STAGES[0]]['input_tokens']=11;self.blocked()
    def test_mismatch_calls(self): self.rows[0]['stages'][STAGES[0]]['model_requests']=2;self.blocked()
    def test_unplanned(self): self.rows[0]['run']=2;self.assertRaises(ValueError,self.check)
    def test_duplicate(self): self.rows.append(self.rows[0]);self.assertRaises(ValueError,self.check)
    def test_unbalanced_plan(self): self.plan.pop();self.assertRaises(ValueError,self.check)
    def test_assisted(self): self.plan[0]['runtime_advanced']=True;self.assertRaises(ValueError,self.check)
    def test_wrong_answer_retained(self): self.rows[2]['answer']='wrong';r=self.check();self.assertEqual(r['status'],'clean_schedule_complete');self.assertEqual(next(g for g in r['clean_matched_descriptive']['groups'] if g['arm']=='B')['passes'],0)
    def test_failed_gateway_retained(self): self.rows[2]['status']='failed';self.rows[2]['gateway']['attempts'][0]['http_status']=429;r=self.blocked();self.assertEqual(next(g for g in r['all_observed_descriptive']['groups'] if g['arm']=='B')['passes'],0)
    def test_wrong_route_plan(self): self.plan[0]['expected_route']='p/other';self.assertRaises(ValueError,self.check)
