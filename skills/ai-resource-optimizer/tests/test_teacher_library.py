import unittest
import sys
import copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from teacher_library import compile_strategy,retrieve,digest

class TeacherLibraryTests(unittest.TestCase):
    def setUp(self):
        self.p=dict(id='math',revision='1',family='rational',student='basic-v1',teacher='strong-v1',strategy='Use exact fractions; check the requested result.',source_revision='trace-1',expires='2027-01-01')
        h=digest(self.p)
        self.e=dict(artifact_sha256=h,student='basic-v1',basis='provider_reported',complete=True,sealed_split=True,matched_conditions=True,runtime_advanced=False,train_ids=['train'],heldout=[dict(id=f'test{i}',baseline_pass=i<3,candidate_pass=True,critical_pass=True,baseline_tokens=100,candidate_tokens=80) for i in range(5)],offline_tokens=100,expected_reuses=10)
        self.r=dict(artifact_sha256=h,approved=True,independent=True,security_reviewed=True,reviewer='reviewer',evidence_id='review-1')
    def compile(self): return compile_strategy(self.p,self.e,self.r,'2026-12-15')
    def status(self): return self.compile()['status']
    def fetch(self,**kw):
        c=self.compile(); args=dict(artifacts=[c['artifact']],trusted_digests=[c['registry_sha256']],family='rational',student='basic-v1',today='2026-12-15');args.update(kw);return retrieve(**args)['status']
    def test_admission(self): self.assertEqual(self.status(),'eligible_for_curated_registry')
    def test_review(self): self.r['approved']=False;self.assertEqual(self.status(),'review_required')
    def test_self_review(self): self.r['reviewer']='strong-v1';self.assertEqual(self.status(),'review_required')
    def test_changed_prompt(self): self.p['strategy']='different';self.assertEqual(self.status(),'review_required')
    def test_synthetic(self): self.e['basis']='synthetic';self.assertEqual(self.status(),'evaluation_required')
    def test_advanced(self): self.e['runtime_advanced']=True;self.assertEqual(self.status(),'evaluation_required')
    def test_model_mismatch(self): self.e['student']='basic-v2';self.assertEqual(self.status(),'evaluation_required')
    def test_overlap(self): self.e['heldout'][0]['id']='train';self.assertEqual(self.status(),'split_overlap')
    def test_duplicate(self): self.e['heldout'][0]['id']='test1';self.assertEqual(self.status(),'split_overlap')
    def test_regression(self): self.e['heldout'][0]['candidate_pass']=False;self.assertEqual(self.status(),'quality_regression')
    def test_critical(self): self.e['heldout'][4]['critical_pass']=False;self.assertEqual(self.status(),'quality_regression')
    def test_cost(self): self.e['offline_tokens']=100000;self.assertEqual(self.status(),'no_net_benefit')
    def test_zero_base(self):
        for r in self.e['heldout']:r['baseline_pass']=False
        self.assertEqual(self.status(),'insufficient_success_evidence')
    def test_expiry(self):
        self.p['expires']='2026-12-14'
        with self.assertRaises(ValueError):self.compile()
    def test_retrieve(self): self.assertEqual(self.fetch(),'review_strategy')
    def test_direct(self): self.assertEqual(self.fetch(direct=True),'direct')
    def test_expired(self): self.assertEqual(self.fetch(today='2027-01-01'),'no_match')
    def test_wrong_model(self): self.assertEqual(self.fetch(student='basic-v2'),'no_match')
    def test_wrong_family(self): self.assertEqual(self.fetch(family='other'),'no_match')
    def test_untrusted(self): self.assertEqual(self.fetch(trusted_digests=[]),'no_match')
    def test_tampered(self):
        c=self.compile();a=copy.deepcopy(c['artifact']);a['strategy']='tampered'
        self.assertEqual(self.fetch(artifacts=[a]),'no_match')
    def test_budget(self): self.assertEqual(self.fetch(budget=128),'budget_exceeded')
    def test_ambiguous(self):
        c=self.compile();a=copy.deepcopy(c['artifact']);a['revision']='2'
        self.assertEqual(self.fetch(artifacts=[c['artifact'],a],trusted_digests=[c['registry_sha256'],digest(a)]),'ambiguous')
    def test_no_allowance(self): self.assertIsNone(self.compile()['allowance_savings'])
