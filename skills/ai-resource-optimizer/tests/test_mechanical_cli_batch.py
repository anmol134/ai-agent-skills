import hashlib,json,os,sqlite3,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
SCRIPT=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(SCRIPT))
import mechanical_query as cli
import mechanical_batch as batch
from mechanical_engine import AuthorizedDataset,platform_supported
from mechanical_inventory import Inventory,enc
sha=lambda b:hashlib.sha256(b).hexdigest()
def term(field,value,op='eq'):return {'field':field,'op':op,'value':value}
class PlatformPolicy(unittest.TestCase):
 def test_unsupported_precedes_any_io(self):
  with patch.object(cli,'platform_supported',return_value=False),patch.object(cli,'control_file',side_effect=AssertionError('unexpected read')):
   self.assertEqual(cli.run('query','/not-used','/not-used','0'*64,'/not-used'),{'status':'HOLD','reason':'unsupported_platform','provider_calls':0})
 def test_platform_policy_actual_if_unsupported(self):
  if platform_supported():self.skipTest('actual POSIX platform')
  self.assertEqual(cli.run('batch','unused','unused','0'*64,'unused')['reason'],'unsupported_platform')
@unittest.skipUnless(platform_supported(),'optional POSIX mechanical capability')
class CLIAndBatch(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name).resolve();self.data=self.root/'data';self.data.mkdir();self.ctrl=self.root/'controls';self.ctrl.mkdir()
  self.rows=[];self.pins=[]
  for i in range(93):
   c=sha(f'record-{i}'.encode());r={'code':c,'approved':True,'amount':i-25,'kind':'python' if i%3==0 else 'text','region':'v1' if i%2 else 'v2'}
   rel=f'records/{c}.json';f=self.data/rel;f.parent.mkdir(exist_ok=True);b=enc(r);f.write_bytes(b);self.pins.append((rel,sha(b)));self.rows.append(r)
  self.cat=self.ctrl/'catalog.json';self.req=self.ctrl/'request.json'
  self.set_cat(self.pins[:25])
  self.q={'version':1,'operation':'lookup','where':[term('code',self.rows[0]['code'])],'select':['amount'],'sum':None}
  self.req.write_bytes(enc(self.q))
 def tearDown(self):self.temp.cleanup()
 def set_cat(self,pins):
  self.cat.write_bytes(enc({'version':1,'records':[{'path':rel,'sha256':h} for rel,h in pins]}));self.pin=sha(self.cat.read_bytes())
 def invoke(self,mode='query',root=None,cat=None,expected=None,req=None):
  return cli.run(mode,str(root or self.data),str(cat or self.cat),expected or self.pin,str(req or self.req))
 def hold(self,**kwargs):
  r=self.invoke(**kwargs);self.assertEqual(r['status'],'HOLD');self.assertEqual(r['provider_calls'],0);self.assertNotIn('results',r)
 def test_actual_lookup(self):
  x=self.invoke();self.assertEqual(x['status'],'OK');self.assertEqual(x['match']['values'],{'amount':-25});self.assertEqual(x['count'],1);self.assertEqual(x['catalog_sha256'],self.pin);self.assertEqual(x['request_sha256'],sha(self.req.read_bytes()))
 def test_actual_filter_negative(self):
  self.req.write_bytes(enc({'version':1,'operation':'filter','where':[term('approved',True)],'select':['amount'],'sum':'amount'}));r=self.invoke()
  self.assertEqual((r['count'],r['total']),(25,sum(x['amount'] for x in self.rows[:25])));self.assertNotIn('matches',r)
 def test_command_status(self):
  argv=[sys.executable,'-B',str(SCRIPT/'mechanical_query.py'),'query','--root',str(self.data),'--catalog',str(self.cat),'--catalog-sha256',self.pin,'--request',str(self.req)]
  proc=subprocess.run(argv,capture_output=True,text=True,check=True);self.assertEqual(json.loads(proc.stdout)['status'],'OK')
  argv[argv.index(self.pin)]='0'*64;proc=subprocess.run(argv,capture_output=True,text=True);self.assertEqual(proc.returncode,2);self.assertEqual(json.loads(proc.stdout)['status'],'HOLD')
 def test_pin_wrong(self):self.hold(expected='0'*64)
 def test_semantic_never_routes(self):
  self.req.write_bytes(enc({'version':1,'operation':'semantic','task':'send something'}));self.hold()
 def test_ambiguous_lookup(self):
  self.q['where']=[term('approved',True)];self.req.write_bytes(enc(self.q));self.hold()
 def test_root_relative(self):self.hold(root=Path('.'))
 def test_filesystem_root_scope_refused(self):self.hold(root=Path('/'))
 def test_control_symlink(self):
  alias=self.ctrl/'alias';alias.symlink_to(self.cat);self.hold(cat=alias)
 def test_control_parent_symlink(self):
  alias=self.root/'alias';alias.symlink_to(self.ctrl,target_is_directory=True);self.hold(cat=alias/self.cat.name)
 def test_root_ancestor_symlink(self):
  sub=self.data/'records';alias=self.root/'fake';alias.symlink_to(self.data,target_is_directory=True)
  # No final-component symlink, but ancestor symlink is refused.
  self.hold(root=alias/'records')
 def test_root_symlink(self):
  alias=self.root/'fake';alias.symlink_to(self.data,target_is_directory=True);self.hold(root=alias)
 def test_source_hardlink(self):
  f=self.data/self.pins[0][0];os.link(f,self.data/'alias.json');self.hold()
 def test_control_hardlink(self):
  os.link(self.cat,self.ctrl/'alias');self.hold()
 def test_fifo(self):
  fifo=self.ctrl/'fifo';os.mkfifo(fifo);self.hold(req=fifo)
 def test_duplicate_catalog(self):
  self.set_cat([self.pins[0],self.pins[0]]);self.hold()
 def test_catalog_path_traversal(self):
  self.set_cat([('../outside',self.pins[0][1])]);self.hold()
 def test_request_too_large(self):
  self.req.write_bytes(b' '*70000);self.hold()
 def test_catalog_too_large(self):
  self.cat.write_bytes(b' '*600000);self.pin=sha(self.cat.read_bytes());self.hold()
 def test_bad_json_duplicate(self):
  self.req.write_bytes(b'{"version":1,"version":1}');self.hold()
 def test_tampered_nonmatching_record(self):
  (self.data/self.pins[20][0]).write_text('{}');self.hold()
 def test_single_catalog_bound(self):
  self.set_cat(self.pins);self.hold()
 def batch_queries(self):
  return [[term('region',v),term('kind',k),term('amount',n,'ge')] for v in ['v1','v2'] for k in ['python','text'] for n in range(-25,35,4)]
 def setup_batch(self,qs=None):
  self.set_cat(self.pins);self.req.write_bytes(enc({'version':1,'queries':qs if qs is not None else self.batch_queries()}))
 def test_batch_actual_sqlite(self):
  self.setup_batch();x=self.invoke(mode='batch');self.assertEqual(x['status'],'OK');self.assertEqual(x['records'],93);self.assertEqual(len(x['results']),60)
  db=sqlite3.connect(':memory:');db.execute('CREATE TABLE rows(code TEXT, amount INTEGER, kind TEXT, region TEXT)')
  db.executemany('INSERT INTO rows VALUES (?,?,?,?)',[(r['code'],r['amount'],r['kind'],r['region']) for r in self.rows])
  for q,out in zip(self.batch_queries(),x['results']):
   v,k,n=[t['value'] for t in q];c,a=db.execute('SELECT COUNT(*),COALESCE(SUM(amount),0) FROM rows WHERE region=? AND kind=? AND amount>=?',(v,k,n)).fetchone();ids=[r[0] for r in db.execute('SELECT code FROM rows WHERE region=? AND kind=? AND amount>=? ORDER BY code',(v,k,n))]
   self.assertEqual(out,{'count':c,'total':a,'codes_sha256':sha(enc(ids))})
 def test_batch_invalid_second_query_no_partial(self):
  self.setup_batch([[term('approved',True)],[term('secret','x')]])
  with patch.object(batch,'_capture',side_effect=AssertionError('unvalidated query read')):
   self.hold(mode='batch')
 def test_batch_max_query(self):
  self.setup_batch([[term('approved',True)]]*129)
  with patch.object(batch,'_capture',side_effect=AssertionError('over-limit query read')):
   self.hold(mode='batch')
 def test_batch_tamper_after_capture(self):
  self.setup_batch();original=batch._capture;target=self.data/self.pins[-1][0];raw=target.read_bytes();calls=[0]
  def modified(inv):
   rows=original(inv);calls[0]+=1
   if calls[0]==1:target.write_text('{}')
   return rows
  try:
   with patch.object(batch,'_capture',side_effect=modified):self.hold(mode='batch')
  finally:target.write_bytes(raw)
  self.assertEqual(sha(target.read_bytes()),self.pins[-1][1])
 def test_batch_unknown_record_path(self):
  self.set_cat([('sample.json',self.pins[0][1])]);self.req.write_bytes(enc({'version':1,'queries':[[term('approved',True)]]}));self.hold(mode='batch')
 def test_batch_incomplete_catalog_approved(self):
  rel,h=self.pins[0];f=self.data/rel;r=json.loads(f.read_bytes());r['approved']=False;b=enc(r);f.write_bytes(b);self.pins[0]=(rel,sha(b));self.setup_batch();self.hold(mode='batch')
 def test_no_source_writes(self):
  self.setup_batch();before={str(f.relative_to(self.root)):sha(f.read_bytes()) for f in self.root.rglob('*') if f.is_file()}
  self.assertEqual(self.invoke(mode='batch')['status'],'OK')
  after={str(f.relative_to(self.root)):sha(f.read_bytes()) for f in self.root.rglob('*') if f.is_file()};self.assertEqual(before,after)
if __name__=='__main__':unittest.main()
