import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from mechanical_engine import platform_supported
import unittest,tempfile,os,json,hashlib
from pathlib import Path
from unittest.mock import patch
from mechanical_engine import *
enc=lambda x:json.dumps(x,ensure_ascii=True,separators=(',',':')).encode();sha=lambda x:hashlib.sha256(x).hexdigest()
@unittest.skipUnless(platform_supported(),"optional POSIX mechanical capability; unavailable on this platform")
class Audit(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()/'root';self.root.mkdir()
  self.data={'code':'SYN-88','approved':True,'amount':22,'kind':'retain','region':'north'}
  self.raw=enc(self.data);(self.root/'item.json').write_bytes(self.raw)
  self.ds=AuthorizedDataset(self.root,(('item.json',sha(self.raw)),));self.q=enc({'version':1,'operation':'filter','where':[{'field':'approved','op':'eq','value':True}],'select':['amount'],'sum':'amount'})
 def tearDown(self):self.tmp.cleanup()
 def fail(self,d,reason,q=None):
  r=route(self.q if q is None else q,d);self.assertEqual(r,{'status':'REFUSED','reason':reason,'provider_calls':0})
 def test_baseline_positive(self):self.assertEqual(route(self.q,self.ds)['total'],22)
 def test_dot_path(self):self.fail(AuthorizedDataset(self.root,(('.',sha(self.raw)),)),'bad_path')
 def test_hardlink(self):
  os.link(self.root/'item.json',self.root/'alias.json')
  self.fail(AuthorizedDataset(self.root,(('item.json',sha(self.raw)),('alias.json',sha(self.raw)))),'hardlink_not_allowed')
  self.fail(self.ds,'hardlink_not_allowed')
 def test_file_alias_identity(self):
  # Case-insensitive filesystems can expose the same inode under distinct spellings even with st_nlink==1.
  alias=self.root/'ITEM.JSON'
  if alias.exists():
   self.fail(AuthorizedDataset(self.root,(('item.json',sha(self.raw)),('ITEM.JSON',sha(self.raw)))),'duplicate_file_identity')
  else:
   # Mock only inode identity to exercise guard with two actual different files pinned/read.
   alias.write_bytes(self.raw)
   import mechanical_engine
   original=mechanical_engine.pinned_read
   def same_identity(fd,rel,digest):
    val,ident=original(fd,rel,digest);return val,(1,2)
   with patch.object(mechanical_engine,'pinned_read',side_effect=same_identity):
    self.fail(AuthorizedDataset(self.root,(('item.json',sha(self.raw)),('ITEM.JSON',sha(self.raw)))),'duplicate_file_identity')
 def test_semantic_text_validation(self):
  for t in ['bad\x00text','bad\ud800text']:
   self.fail(None,'semantic_shape',enc({'version':1,'operation':'semantic','task':t}))
  self.assertEqual(route(enc({'version':1,'operation':'semantic','task':'Line 1\nLine 2'}),None)['status'],'NEEDS_MODEL')
 def test_relative_root(self):
  self.fail(AuthorizedDataset(Path('root'),self.ds.pins),'absolute_root_required')
 def test_simulated_unsupported_platform(self):
  import mechanical_engine
  with patch.object(mechanical_engine.os,'name','nt'):
   self.fail(self.ds,'unsupported_platform')
 def test_oversized_literal_and_nonfinite(self):
  for literal,err in [(b'9'*15000,'number_literal_bound'),(b'1e999','nonfinite')]:
   raw=b'{"code":"SYN","approved":true,"amount":10,"kind":"retain","region":"north","extra":'+literal+b'}'
   p=self.root/'num.json';p.write_bytes(raw)
   self.fail(AuthorizedDataset(self.root,(('num.json',sha(raw)),)),err)
 def test_link_count_change_detected(self):
  # Changing link count after descriptor open should be rejected even if bytes unchanged.
  import mechanical_engine
  original=mechanical_engine.os.fstat;calls=[0]
  def changing(fd):
   value=original(fd);calls[0]+=1
   if calls[0]==1:os.link(self.root/'item.json',self.root/'late-alias.json')
   return value
  with patch.object(mechanical_engine.os,'fstat',side_effect=changing):
   self.fail(self.ds,'source_changed')
 def test_root_symlink_refused(self):
  sy=Path(self.tmp.name).resolve()/'fake-root';sy.symlink_to(self.root,target_is_directory=True)
  self.fail(AuthorizedDataset(sy,self.ds.pins),'source_access')
if __name__=='__main__':unittest.main(verbosity=2)
