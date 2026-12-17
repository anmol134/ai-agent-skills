import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'pilot'))
from score import score
from prompt_intelligence import STAGES
class PilotTests(unittest.TestCase):
    def setUp(self):
        self.key={'t':[dict(kind='exact',expected={'ok':True})]}
        self.r=dict(task='t',arm='A',model='test',variant='default',environment='test',cache_regime='fresh',run=1,status='completed',answer={'ok':True},runtime_advanced=False,measurement_basis='unknown')
    def test_pass(self): self.assertEqual(score(self.key,[self.r])['groups'][0]['passes'],1)
    def test_unknown_usage(self): self.assertIsNone(score(self.key,[self.r])['groups'][0]['gross_tokens'])
    def test_wrong_type(self): self.r['answer']={'ok':1};self.assertEqual(score(self.key,[self.r])['groups'][0]['passes'],0)
    def test_failure(self): self.r['status']='failed';self.assertEqual(score(self.key,[self.r])['groups'][0]['passes'],0)
    def test_duplicate(self):
        with self.assertRaises(ValueError):score(self.key,[self.r,self.r])
    def test_assistance_separate(self):
        r=dict(self.r,runtime_advanced=True,run=2);self.assertEqual(len(score(self.key,[self.r,r])['groups']),2)
    def test_failed_cost_counted(self):
        st={s:dict(input_tokens=10,output_tokens=0,cached_input_tokens=0,reasoning_output_tokens=0,model_requests=0,user_interventions=0,compaction_tokens=0) for s in STAGES}
        a=dict(self.r,measurement_basis='provider_reported',complete_accounting=True,stages=st);b=dict(a,run=2,status='failed');out=score(self.key,[a,b])['groups'][0];self.assertEqual(out['gross_per_success'],140)
if __name__=='__main__':unittest.main()
