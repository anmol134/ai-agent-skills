import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from mechanical_engine import platform_supported
import unittest,tempfile,json,hashlib
from pathlib import Path
from dataclasses import replace
from mechanical_obligation import *
from mechanical_engine import AuthorizedDataset,Reject
@unittest.skipUnless(platform_supported(),"optional POSIX mechanical capability; unavailable on this platform")
class TestGuard(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name).resolve();self.pins=[]
  for i,(a,v) in enumerate([(True,7),(False,13),(True,19)]):
   p=self.root/f'{i}.json';b=canonical({'code':f'c{i}','approved':a,'amount':v,'kind':'retain','region':'east'});p.write_bytes(b);self.pins.append((p.name,digest(b)))
  self.session=TrustedSession((('fixture',AuthorizedDataset(self.root,tuple(self.pins))),),frozenset(['fixture']),False)
  self.req=AuthorizedMechanicalRequest('fixture','F-91',canonical({'version':1,'operation':'filter','where':[{'field':'approved','op':'eq','value':True}],'select':['amount'],'sum':'amount'}),True)
  self.now=0
 def tearDown(self):self.t.cleanup()
 def g(self,r=None):return Guard(r or self.req,self.session,clock=lambda:self.now,ttl=10)
 def call(self,g):self.assertEqual(g.tool_callback('F-91'),{'amount':26})
 def final(self,g,text='26',receipt=None,calls=1,outputs=1):
  return g.finalize(text,tool_calls=calls,tool_outputs=outputs,receipt=g.host_receipt() if receipt is None else receipt)
 def test_exact(self):
  g=self.g();self.call(g);r=self.final(g);self.assertEqual(r['status'],'VERIFIED_MODEL_COPY');self.assertTrue(r['model_verified']);self.assertEqual(r['amount'],26)
 def test_wrong_recovery(self):
  g=self.g();self.call(g);r=self.final(g,'12');self.assertEqual(r['status'],'RECOVERED_HOST');self.assertFalse(r['model_verified']);self.assertEqual(r['amount'],26)
 def test_no_recovery_wrong(self):
  g=self.g(replace(self.req,allow_direct_recovery=False));self.call(g)
  self.assertEqual(self.final(g,'12')['status'],'HOLD')
 def test_missing_recovery(self):
  g=self.g();r=g.finalize('26',tool_calls=0,tool_outputs=0,receipt=None);self.assertEqual(r['status'],'RECOVERED_HOST');self.assertEqual(r['reason'],'missing_tool');self.assertFalse(r['model_verified'])
 def test_missing_hold(self):
  g=self.g(replace(self.req,allow_direct_recovery=False));self.assertEqual(g.finalize('26',tool_calls=0,tool_outputs=0,receipt=None)['status'],'HOLD')
 def test_wrong_key(self):
  g=self.g();self.assertEqual(g.tool_callback('OTHER'),{'status':'REFUSED'});self.assertEqual(self.final(g)['status'],'HOLD')
 def test_duplicate_callback(self):
  g=self.g();self.call(g);self.assertEqual(g.tool_callback('F-91'),{'status':'REFUSED'});self.assertEqual(self.final(g)['status'],'HOLD')
 def test_forged_trace(self):
  for c,o in [(1,1),(0,1),(1,0),(2,2),(True,1),(-1,0)]:
   g=self.g();self.assertEqual(g.finalize('26',tool_calls=c,tool_outputs=o,receipt=None)['status'],'HOLD')
 def test_trace_lost_after_actual(self):
  g=self.g();self.call(g);self.assertEqual(g.finalize('26',tool_calls=0,tool_outputs=0,receipt=None)['status'],'HOLD')
 def test_cross_invocation(self):
  g,h=self.g(),self.g();self.call(g);self.call(h);self.assertEqual(self.final(g,receipt=h.host_receipt())['status'],'HOLD')
 def test_model_receipt_injection(self):
  g=self.g();self.call(g);self.assertEqual(self.final(g,receipt={'payload':'fake','mac':'fake'})['status'],'HOLD')
 def test_tampered_amount(self):
  g=self.g();self.call(g);r=g.host_receipt();b=json.loads(r.payload);b['amount']=99;self.assertEqual(self.final(g,receipt=replace(r,payload=canonical(b)))['status'],'HOLD')
 def test_tampered_receipt_sig(self):
  g=self.g();self.call(g);r=g.host_receipt();self.assertEqual(self.final(g,receipt=replace(r,mac='0'*64))['status'],'HOLD')
 def test_expired(self):
  g=self.g();self.call(g);self.now=10;self.assertEqual(self.final(g)['status'],'HOLD')
 def test_replayed(self):
  g=self.g();self.call(g);self.assertEqual(self.final(g)['status'],'VERIFIED_MODEL_COPY');self.assertEqual(self.final(g)['status'],'HOLD')
 def test_source_mutated_after_receipt(self):
  g=self.g();self.call(g);(self.root/'0.json').write_text('{}');self.assertEqual(self.final(g)['status'],'HOLD')
 def test_nonmatching_source_changed(self):
  g=self.g();self.call(g);(self.root/'1.json').write_text('{}');self.assertEqual(self.final(g)['status'],'HOLD')
 def test_source_changed_before_callback(self):
  g=self.g();(self.root/'0.json').write_text('{}');self.assertEqual(g.tool_callback('F-91'),{'status':'REFUSED'});self.assertEqual(self.final(g)['status'],'HOLD')
 def test_unauthorized_dataset(self):
  with self.assertRaises(ValueError):self.g(replace(self.req,dataset_id='private_other'))
 def test_semantic_refusal(self):
  with self.assertRaises(ValueError):self.g(replace(self.req,query_bytes=canonical({'version':1,'operation':'semantic','task':'anything'})))
 def test_scope_arbitrary_path(self):
  with self.assertRaises(ValueError):self.g(replace(self.req,tool_key='../outside'))
 def test_noncanonical_model_output_recovered(self):
  for x in ['26 apples','{"amount":26}','026','26\n0',26,True,'26'*1000]:
   g=self.g();self.call(g);self.assertEqual(self.final(g,x)['status'],'RECOVERED_HOST')
 def test_lookup(self):
  q={'version':1,'operation':'lookup','where':[{'field':'code','op':'eq','value':'c1'}],'select':['amount'],'sum':None};g=self.g(replace(self.req,query_bytes=canonical(q)))
  self.assertEqual(g.tool_callback('F-91'),{'amount':13});self.assertEqual(self.final(g,'13')['status'],'VERIFIED_MODEL_COPY')
 def test_ambiguous_lookup(self):
  q={'version':1,'operation':'lookup','where':[{'field':'approved','op':'eq','value':True}],'select':['amount'],'sum':None};g=self.g(replace(self.req,query_bytes=canonical(q)))
  self.assertEqual(g.tool_callback('F-91'),{'status':'REFUSED'});self.assertEqual(self.final(g)['status'],'HOLD')
 def test_malformed_query(self):
  for v in [b'{"operation":"filter","operation":"lookup"}',b'{"operation":"filter","select":["amount"],"sum":null}',b'{}']:
   with self.assertRaises((ValueError,Reject)):self.g(replace(self.req,query_bytes=v))
 def test_recovery_tampered_source(self):
  g=self.g();(self.root/'0.json').write_text('{}');self.assertEqual(g.finalize('26',tool_calls=0,tool_outputs=0,receipt=None)['status'],'HOLD')
 def test_concurrent_callbacks(self):
  from concurrent.futures import ThreadPoolExecutor
  g=self.g()
  with ThreadPoolExecutor(max_workers=8) as ex:results=list(ex.map(lambda _:g.tool_callback('F-91'),range(8)))
  self.assertEqual(results.count({'amount':26}),1);self.assertEqual(results.count({'status':'REFUSED'}),7)
  self.assertEqual(self.final(g)['status'],'HOLD')
 def test_concurrent_finalization(self):
  from concurrent.futures import ThreadPoolExecutor
  g=self.g();self.call(g);r=g.host_receipt()
  with ThreadPoolExecutor(max_workers=8) as ex:results=list(ex.map(lambda _:g.finalize('26',tool_calls=1,tool_outputs=1,receipt=r),range(8)))
  self.assertEqual(sum(x['status']=='VERIFIED_MODEL_COPY' for x in results),1)
  self.assertEqual(sum(x['status']=='HOLD' for x in results),7)
if __name__=='__main__':unittest.main(verbosity=2)
