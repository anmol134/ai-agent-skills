import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from mechanical_engine import platform_supported
import unittest,tempfile,json,random,hashlib
from pathlib import Path
from unittest.mock import patch
from mechanical_engine import AuthorizedDataset
from mechanical_dispatch import *
enc=lambda x:json.dumps(x,ensure_ascii=True,separators=(',',':')).encode()
sha=lambda b:hashlib.sha256(b).hexdigest()
@unittest.skipUnless(platform_supported(),"optional POSIX mechanical capability; unavailable on this platform")
class DispatchTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();root=Path(self.tmp.name).resolve()
  self.registry=[]
  for name,code,amount in [('work-a','A-11',11),('work-b','B-44',44)]:
   p=root/name;p.mkdir();b=enc({'code':code,'approved':True,'amount':amount,'kind':'retain','region':'north','extra':'fictional'})
   (p/'item.json').write_bytes(b);self.registry.append((name,AuthorizedDataset(p,(('item.json',sha(b)),))))
  self.session=TrustedSession(tuple(self.registry),frozenset({'work-a'}))
  self.q={'version':1,'operation':'filter','where':[{'field':'approved','op':'eq','value':True}],'select':['amount'],'sum':'amount'}
 def tearDown(self):self.tmp.cleanup()
 def call(self,d,q=None,s=None):return dispatch(enc({'dataset_id':d,'query':q if q is not None else self.q}),s if s is not None else self.session)
 def test_exact_authorized(self):
  out=self.call('work-a');self.assertEqual(out['total'],11);self.assertEqual(out['provider_calls'],0)
 def test_explicit_separate_authorization(self):
  b=TrustedSession(tuple(self.registry),frozenset({'work-b'}))
  self.assertEqual(self.call('work-b',s=b)['total'],44);self.assertEqual(self.call('work-a',s=b)['status'],'REFUSED')
 def test_cross_project_denial_before_read(self):
  with patch('mechanical_engine.pinned_read',side_effect=AssertionError('unexpected cross-project read')):
   self.assertEqual(self.call('work-b'),self.call('not-existing'))
   self.assertEqual(self.call('work-b'),{'status':'REFUSED','reason':'dataset_not_authorized','provider_calls':0})
   for bad in ['WORK-A','work-a/../work-b','../work-b','work-a\x00','work-a ','work-a\n','work-а']:
    with self.subTest(bad=bad):self.assertEqual(self.call(bad)['reason'],'dataset_not_authorized')
 def test_no_dataset_in_request_body(self):
  for d in ['root','pins','registry','allow_semantic_marker','allowed_ids','authorization']:
   v={'dataset_id':'work-a','query':self.q,d:'forged'}
   self.assertEqual(dispatch(enc(v),self.session)['status'],'REFUSED')
 def test_semantic_marker_no_read_or_provider(self):
  q={'version':1,'operation':'semantic','task':'Summarize authorized fictional notes'}
  with patch('mechanical_engine.pinned_read',side_effect=AssertionError('unexpected read')):
   self.assertEqual(self.call('work-a',q)['reason'],'semantic_marker_not_authorized')
   s=TrustedSession(tuple(self.registry),frozenset({'work-a'}),True)
   self.assertEqual(self.call('work-a',q,s)['status'],'NEEDS_MODEL')
   self.assertEqual(self.call('work-a',q,s)['provider_calls'],0)
   self.assertEqual(self.call('work-b',q,s)['reason'],'dataset_not_authorized')
 def test_invalid_registry(self):
  for s in [TrustedSession(tuple(self.registry+[self.registry[0]]),frozenset({'work-a'})),TrustedSession(tuple(self.registry),frozenset({'unknown'})),TrustedSession(tuple(self.registry),frozenset({'work-a'}),1)]:
   self.assertEqual(self.call('work-a',s=s)['status'],'REFUSED')
 def test_duplicate_outer_keys(self):
  raw=b'{"dataset_id":"work-a","dataset_id":"work-b","query":{}}'
  self.assertEqual(dispatch(raw,self.session)['reason'],'duplicate_key')
 def test_unknown_or_forged_session(self):
  self.assertEqual(dispatch(enc({'dataset_id':'work-a','query':self.q}),None)['reason'],'session_required')
 def test_fuzz_no_source_read(self):
  rng=random.Random(62874); atoms=[None,True,False,1,-1,{},[],{'x':1},[1],'' ,'x'*100]
  options=[]
  for i in range(300):
   mode=i%5
   if mode==0:raw=enc(rng.choice(atoms))
   elif mode==1:raw=enc({'dataset_id':rng.choice(atoms),'query':rng.choice(atoms)})
   elif mode==2:raw=enc({'dataset_id':'work-a','query':rng.choice(atoms)})
   elif mode==3:raw=bytes(rng.randrange(256) for _ in range(rng.randrange(1,150)))
   else:raw=enc({'dataset_id':'work-a','query':dict(self.q,where=[{'field':rng.choice(atoms),'op':'eq','value':rng.choice(atoms)}])})
   options.append(raw)
  with patch('mechanical_engine.pinned_read',side_effect=AssertionError('unexpected source read')):
   for i,raw in enumerate(options):
    with self.subTest(i=i):
     result=dispatch(raw,self.session);self.assertEqual(result['status'],'REFUSED');self.assertEqual(result['provider_calls'],0)
if __name__=='__main__':unittest.main(verbosity=2)
