"""AROCE opt-in, read-only, source-pinned mechanical CLI. No provider calls."""
import argparse,hashlib,json,os,re,stat,sys
from pathlib import Path
from mechanical_engine import AuthorizedDataset,Reject,canonical_path,open_absolute_root,platform_supported,strict_json,parse_query
from mechanical_dispatch import TrustedSession,dispatch
from mechanical_inventory import Inventory,enc
from mechanical_batch import execute_batch
MAX_CATALOG=512*1024
MAX_REQUEST=65536
def sha(data):return hashlib.sha256(data).hexdigest()
def control_file(path,maximum):
 path=Path(path)
 if not path.is_absolute():path=Path.cwd()/path
 if '..' in path.parts or not path.name:raise Reject('control_path')
 root=open_absolute_root(path.parent)
 try:
  fd=os.open(path.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=root)
  try:
   st=os.fstat(fd)
   if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size>maximum:raise Reject('control_file_type_or_bound')
   chunks=[];n=0
   while True:
    v=os.read(fd,min(8192,maximum+1-n))
    if not v:break
    n+=len(v);chunks.append(v)
    if n>maximum:raise Reject('control_bound')
   after=os.fstat(fd)
   if (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_nlink)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns,after.st_nlink):raise Reject('control_file_changed')
   return b''.join(chunks)
  finally:os.close(fd)
 finally:os.close(root)
def catalog(raw,expected):
 if type(expected) is not str or not re.fullmatch('[0-9a-f]{64}',expected) or sha(raw)!=expected:raise Reject('catalog_pin_mismatch')
 obj=strict_json(raw)
 if type(obj) is not dict or set(obj)!={'version','records'} or type(obj['version']) is not int or obj['version']!=1 or type(obj['records']) is not list or not 1<=len(obj['records'])<=2560:raise Reject('catalog_shape')
 pins=[];seen=set()
 for item in obj['records']:
  if type(item) is not dict or set(item)!={'path','sha256'}:raise Reject('catalog_record')
  rel,h=item['path'],item['sha256'];canonical_path(rel)
  if type(h) is not str or not re.fullmatch('[0-9a-f]{64}',h) or rel in seen:raise Reject('catalog_record')
  seen.add(rel);pins.append((rel,h))
 return tuple(pins)
def run(mode,root,catalog_path,expected,request_path):
 if not platform_supported():return {'status':'HOLD','reason':'unsupported_platform','provider_calls':0}
 try:
  root=Path(root)
  if not root.is_absolute() or root.anchor!='/' or '..' in root.parts:raise Reject('absolute_root_required')
  if root==Path('/'):raise Reject('root_scope_too_broad')
  raw=control_file(catalog_path,MAX_CATALOG);pins=catalog(raw,expected);request=control_file(request_path,MAX_REQUEST)
  req=strict_json(request)
  if mode=='query':
   q=parse_query(request)
   if q.get('operation') not in ('lookup','filter'):raise Reject('mechanical_only')
   if len(pins)>64:raise Reject('query_catalog_bound')
   ds=AuthorizedDataset(root,pins);session=TrustedSession((('authorized',ds),),frozenset(['authorized']),False)
   out=dispatch(enc({'dataset_id':'authorized','query':q}),session)
   if out.get('status')!='OK':return {'status':'HOLD','reason':out.get('reason',out.get('status','source_refused')),'provider_calls':0}
   matches=out['matches'];result={'status':'OK','count':out['count'],'evidence_sha256':sha(enc(matches)),'provider_calls':0}
   if 'total' in out:result['total']=out['total']
   if q['operation']=='lookup':result['match']=matches[0]
  elif mode=='batch':
   if type(req) is not dict or set(req)!={'version','queries'} or type(req['version']) is not int or req['version']!=1:raise Reject('batch_shape')
   codes=[]
   for rel,h in pins:
    m=re.fullmatch(r'records/([a-f0-9]{64})\.json',rel)
    if not m:raise Reject('inventory_record_path')
    codes.append(m.group(1))
   groups=[]
   for i in range(0,len(pins),40):groups.append(('shard-'+str(i//40),AuthorizedDataset(root,pins[i:i+40])))
   result=execute_batch(Inventory(tuple(groups),frozenset(codes),frozenset(k for k,_ in groups)),req['queries'])
   if result.get('status')!='OK':return result
  else:raise Reject('mode')
  result.update({'catalog_sha256':sha(raw),'request_sha256':sha(request),'source_trust':'caller-authorized pinned data'})
  if len(enc(result))>65536:raise Reject('output_bound')
  return result
 except Reject as e:return {'status':'HOLD','reason':e.reason,'provider_calls':0}
 except (OSError,ValueError,TypeError,AttributeError,KeyError,RecursionError,UnicodeError):return {'status':'HOLD','reason':'invalid_or_unverified_input','provider_calls':0}
def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('mode',choices=['query','batch'])
 parser.add_argument('--root',required=True)
 parser.add_argument('--catalog',required=True)
 parser.add_argument('--catalog-sha256',required=True)
 parser.add_argument('--request',required=True)
 args=parser.parse_args(argv)
 result=run(args.mode,args.root,args.catalog,args.catalog_sha256,args.request)
 print(json.dumps(result,ensure_ascii=True,sort_keys=True,separators=(',',':')))
 return 0 if result['status']=='OK' else 2
if __name__=='__main__':sys.exit(main())
