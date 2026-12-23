import sys
from pathlib import Path
import unittest
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'pilot'))
from gateway_guard import inspect_trial

class GatewayGuard(unittest.TestCase):
    def setUp(self):
        self.route='provider/model'
        self.call={'headers':{'X-Routed-Via':self.route,'X-Fallback-Attempts':'0','X-FreeLLM-Compress':'off'},'http_status':200,'cache_hit':False,'measurement_basis':'provider_reported','usage':{'prompt_tokens':100,'completion_tokens':20}}
    def runcheck(self, **kw):
        opts=dict(cache_disabled_confirmed=True,compression_off_confirmed=True,accounting_complete=True);opts.update(kw)
        return inspect_trial(self.route,[self.call],**opts)
    def test_clean(self):
        r=self.runcheck();self.assertEqual(r['status'],'eligible_for_matched_comparison');self.assertEqual(r['gross_tokens'],120);self.assertIsNone(r['allowance_savings'])
    def test_switch(self):
        self.call['headers']['X-Routed-Via']='other/model';self.assertIn('model_switch',self.runcheck()['issues'])
    def test_missing_route(self):
        del self.call['headers']['X-Routed-Via'];self.assertEqual(self.runcheck()['status'],'unverified')
    def test_fallback(self):
        self.call['headers']['X-Fallback-Attempts']='2';r=self.runcheck();self.assertIn('gateway_fallback',r['issues']);self.assertIsNone(r['gross_tokens'])
    def test_trail(self):
        self.call['headers']['X-Fallback-Trail']='failed';self.assertIn('gateway_fallback',self.runcheck()['issues'])
    def test_missing_fallback(self):
        del self.call['headers']['X-Fallback-Attempts'];self.assertIn('fallback_unconfirmed',self.runcheck()['unknowns'])
    def test_confirmed_no_fallback(self):
        del self.call['headers']['X-Fallback-Attempts'];self.call['no_fallback_confirmed']=True;self.assertEqual(self.runcheck()['status'],'eligible_for_matched_comparison')
    def test_invalid_fallback(self):
        self.call['headers']['X-Fallback-Attempts']='-1';self.assertEqual(self.runcheck()['status'],'unverified')
    def test_compression(self):
        self.call['headers']['X-FreeLLM-Compress']='standard; saved~=500';self.assertIn('gateway_compression',self.runcheck()['issues'])
    def test_unknown_compression(self):
        self.assertEqual(self.runcheck(compression_off_confirmed=False)['status'],'unverified')
    def test_cache_hit(self):
        self.call['cache_hit']=True;self.assertIn('cache_hit',self.runcheck()['issues'])
    def test_unknown_cache(self):
        del self.call['cache_hit'];self.assertIn('cache_result_unconfirmed',self.runcheck()['unknowns'])
    def test_cache_config(self):
        self.assertEqual(self.runcheck(cache_disabled_confirmed=False)['status'],'unverified')
    def test_failed(self):
        self.call['http_status']=429;r=self.runcheck();self.assertIn('gateway_call_failed',r['issues']);self.assertIsNone(r['gross_tokens'])
    def test_estimate(self):
        self.call['measurement_basis']='estimated';self.assertIsNone(self.runcheck()['gross_tokens'])
    def test_missing_accounting(self):
        self.assertIsNone(self.runcheck(accounting_complete=False)['gross_tokens'])
    def test_bool_tokens(self):
        self.call['usage']['prompt_tokens']=True;self.assertIsNone(self.runcheck()['gross_tokens'])
    def test_negative_tokens(self):
        self.call['usage']['completion_tokens']=-1;self.assertIsNone(self.runcheck()['gross_tokens'])
    def test_multiple_calls(self):
        r=inspect_trial(self.route,[self.call,deepcopy(self.call)],cache_disabled_confirmed=True,compression_off_confirmed=True,accounting_complete=True);self.assertEqual(r['gross_tokens'],240)
    def test_duplicate_header(self):
        self.call['headers']['x-routed-via']='other/model';self.assertRaises(ValueError,self.runcheck)
    def test_auto(self):
        self.route='provider/auto:fast';self.assertRaises(ValueError,self.runcheck)
    def test_empty_calls(self):
        self.assertRaises(ValueError,inspect_trial,self.route,[])
