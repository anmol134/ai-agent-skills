import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from amplification import compute,verify,decide

class AmplificationTests(unittest.TestCase):
    def base(self,**kw):
        return dict(dict(token_budget=1000,initial_overhead_tokens=50,checks=[{'kind':'exact','expected':'ok'}],next_call_upper_bound={'basic':200,'advanced':500}),**kw)
    def row(self,candidate='bad',gross_tokens=200,model_tier='basic'):
        return dict(candidate=candidate,gross_tokens=gross_tokens,model_tier=model_tier)
    def test_arithmetic(self): self.assertEqual(compute('divide',['1','3']),'1/3')
    def test_decimal(self): self.assertEqual(compute('add',['0.1','0.2']),'3/10')
    def test_no_code(self):
        with self.assertRaises(ValueError): compute('add',['__import__("os")','2'])
    def test_zero(self):
        with self.assertRaises(ValueError): compute('divide',['1','0'])
    def test_arithmetic_verify(self): self.assertEqual(verify('0.5',[dict(kind='arithmetic',operation='divide',operands=['1','2'])])['status'],'pass')
    def test_bool_type(self): self.assertEqual(verify(True,[dict(kind='exact',expected=1)])['status'],'fail')
    def test_literal_insufficient(self): self.assertEqual(verify('abc',[dict(kind='literal',expected='a')])['status'],'unknown')
    def test_no_checks(self): self.assertEqual(verify('abc',[])['status'],'unknown')
    def test_start(self): self.assertEqual(decide(self.base())['action'],'basic')
    def test_direct(self): self.assertEqual(decide(self.base(direct=True))['action'],'direct')
    def test_pass(self): self.assertEqual(decide(self.base(history=[self.row('ok')]))['action'],'deliver')
    def test_retry(self): self.assertEqual(decide(self.base(history=[self.row()]))['action'],'basic')
    def test_escalate(self): self.assertEqual(decide(self.base(history=[self.row()],allow_advanced=True))['action'],'advanced')
    def test_budget(self): self.assertEqual(decide(self.base(history=[self.row(gross_tokens=800)]))['action'],'stop')
    def test_unknown(self): self.assertEqual(decide(self.base(history=[self.row(gross_tokens=None)]))['action'],'stop')
    def test_initial_unknown(self): self.assertEqual(decide(self.base(initial_overhead_tokens=None))['action'],'stop')
    def test_repeated(self): self.assertEqual(decide(self.base(history=[self.row(),self.row()],max_attempts=3))['reason'],'repeated candidate')
    def test_attempt_cap(self): self.assertEqual(decide(self.base(history=[self.row(),self.row('different')]))['reason'],'attempt cap')
    def test_high_risk(self): self.assertEqual(decide(self.base(risk='high'))['action'],'human_review')
    def test_unknown_verifier(self): self.assertEqual(decide(self.base(checks=[],history=[self.row()]))['action'],'review')
    def test_advanced_failure(self): self.assertEqual(decide(self.base(history=[self.row(model_tier='advanced')]))['action'],'review')
    def test_no_allowance_claim(self): self.assertIsNone(decide(self.base())['allowance_consumption'])
    def test_missing_bound(self): self.assertEqual(decide(self.base(next_call_upper_bound={}))['action'],'stop')
    def test_overrun_disclosed(self):
        result=decide(self.base(history=[self.row('ok',gross_tokens=1100)]))
        self.assertTrue(result['observed_budget_exceeded'])
        self.assertEqual(result['action'],'deliver')
    def test_zero_denominator(self):
        with self.assertRaises(ValueError): compute('add',['1/0','2'])
    def test_after_success(self):
        with self.assertRaises(ValueError): decide(self.base(history=[self.row('ok'),self.row()]))

if __name__=='__main__': unittest.main()
