"""Private, local read-only deterministic query prototype; explicit grammar, not natural-language classifier."""
from pathlib import Path,PurePosixPath
from dataclasses import dataclass
import os,stat,hashlib,json,re,math
MAX_FILES=64;MAX_FILE=65536;MAX_QUERY=8192;MAX_TERMS=8;MAX_INT=10**12
TYPES={'code':str,'approved':bool,'amount':int,'kind':str,'region':str}
SAFE_OPS={'lookup','filter'}
class Reject(Exception):
 def __init__(self,reason):self.reason=reason
def unique_pairs(pairs):
 d={}
 for k,v in pairs:
  if k in d:raise Reject('duplicate_key')
  d[k]=v
 return d
def bad_constant(v):raise Reject('nonfinite')
def bounded_int(text):
 if len(text.lstrip('-'))>18:raise Reject('number_literal_bound')
 return int(text)
def bounded_float(text):
 if len(text)>64:raise Reject('number_literal_bound')
 v=float(text)
 if not math.isfinite(v):raise Reject('nonfinite')
 return v
def strict_json(data):
 try:return json.loads(data.decode('utf-8','strict') if type(data) is bytes else data,object_pairs_hook=unique_pairs,parse_constant=bad_constant,parse_int=bounded_int,parse_float=bounded_float)
 except (ValueError,UnicodeDecodeError,RecursionError,TypeError):raise Reject('invalid_json')
def valid_scalar(field,x):
 t=TYPES.get(field)
 if t is None or type(x) is not t:raise Reject('wrong_scalar_type')
 if t is int and abs(x)>MAX_INT:raise Reject('integer_bound')
 if t is str and (len(x)>128 or any(ord(c)<32 or 0xD800<=ord(c)<=0xDFFF for c in x)):raise Reject('string_bound')
 return x
def canonical_path(raw):
 if type(raw) is not str or not raw or len(raw)>350 or '\\' in raw or any(ord(c)<32 or 0xD800<=ord(c)<=0xDFFF for c in raw):raise Reject('bad_path')
 p=PurePosixPath(raw)
 if not p.parts or p.is_absolute() or str(p)!=raw or any(a in ('','..','.') for a in p.parts):raise Reject('bad_path')
 return p.parts
def platform_supported():
 return os.name=='posix' and all(hasattr(os,k) for k in ('O_DIRECTORY','O_NOFOLLOW','O_NONBLOCK')) and os.open in os.supports_dir_fd
def open_absolute_root(root):
 # Every path component is descriptor-relative and must be a real directory.
 # Caller supplies a trusted canonical absolute path; no implicit symlink resolution.
 if not platform_supported():raise Reject('unsupported_platform')
 if not isinstance(root,Path) or not root.is_absolute() or root.anchor!='/' or any(x=='..' for x in root.parts):raise Reject('absolute_root_required')
 try:fd=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
 except OSError:raise Reject('source_access')
 try:
  for part in root.parts[1:]:
   nxt=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd);os.close(fd);fd=nxt
  return fd
 except OSError:
  os.close(fd);raise Reject('source_access')
def pinned_read(rootfd,rel,digest):
 parts=canonical_path(rel)
 if not re.fullmatch(r'[0-9a-f]{64}',str(digest)):raise Reject('bad_pin')
 fd=os.dup(rootfd)
 try:
  for part in parts[:-1]:
   nxt=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd);os.close(fd);fd=nxt
  filefd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
  try:
   before=os.fstat(filefd)
   if not stat.S_ISREG(before.st_mode) or before.st_size>MAX_FILE:raise Reject('file_type_or_bound')
   if before.st_nlink!=1:raise Reject('hardlink_not_allowed')
   chunks=[];n=0
   while True:
    b=os.read(filefd,min(8192,MAX_FILE+1-n))
    if not b:break
    n+=len(b);chunks.append(b)
    if n>MAX_FILE:raise Reject('file_bound')
   after=os.fstat(filefd)
   if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns,before.st_nlink)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns,after.st_nlink):raise Reject('source_changed')
   raw=b''.join(chunks)
   if hashlib.sha256(raw).hexdigest()!=digest:raise Reject('pin_mismatch')
   val=strict_json(raw)
   if type(val) is not dict:raise Reject('record_shape')
   for key in TYPES:
    if key not in val:raise Reject('missing_field')
    valid_scalar(key,val[key])
   return val,(before.st_dev,before.st_ino)
  finally:os.close(filefd)
 except OSError:raise Reject('source_access')
 finally:os.close(fd)
@dataclass(frozen=True)
class AuthorizedDataset:
 # Trusted caller passes an already-authorized private root and exact path/hash pairs.
 # Never constructed from untrusted request fields.
 root:Path
 pins:tuple
def parse_query(raw):
 if type(raw) is not bytes or not 0<len(raw)<=MAX_QUERY:raise Reject('request_bound')
 q=strict_json(raw)
 if type(q) is not dict or type(q.get('version')) is not int or q['version']!=1:raise Reject('version_or_shape')
 op=q.get('operation')
 if op=='semantic':
  if set(q)!={'version','operation','task'} or type(q['task']) is not str or not q['task'].strip() or len(q['task'])>512 or any((ord(c)<32 and c not in '\n\t') or 0xD800<=ord(c)<=0xDFFF for c in q['task']):raise Reject('semantic_shape')
  return q # No actual model call or data read.
 if op not in SAFE_OPS:raise Reject('unsupported_operation')
 if set(q)!={'version','operation','where','select','sum'}:raise Reject('request_fields')
 terms=q['where'];select=q['select'];total=q['sum']
 if type(terms) is not list or not 1<=len(terms)<=MAX_TERMS:raise Reject('terms_bound')
 if type(select) is not list or not 1<=len(select)<=len(TYPES) or any(type(k) is not str or k not in TYPES for k in select) or len(set(select))!=len(select):raise Reject('select_fields')
 if total is not None and total!='amount':raise Reject('sum_field')
 if op=='lookup' and total is not None:raise Reject('lookup_sum')
 for t in terms:
  if type(t) is not dict or set(t)!={'field','op','value'} or type(t['field']) is not str:raise Reject('term_shape')
  field=t['field'];op2=t['op']
  valid_scalar(field,t['value'])
  if op2 not in ('eq','ge','le') or op2!='eq' and TYPES[field] is not int:raise Reject('operator')
 return q
def route(raw,dataset):
 try:
  q=parse_query(raw)
  if q['operation']=='semantic':return {'status':'NEEDS_MODEL','reason':'explicit_semantic_request','provider_calls':0}
  if type(dataset) is not AuthorizedDataset:raise Reject('dataset_required')
  if not platform_supported():raise Reject('unsupported_platform')
  if not isinstance(dataset.root,Path) or not dataset.root.is_absolute():raise Reject('absolute_root_required')
  pins=dataset.pins
  if type(pins) is not tuple or not 1<=len(pins)<=MAX_FILES:raise Reject('dataset_bound')
  seen=set()
  for pair in pins:
   if type(pair) is not tuple or len(pair)!=2:raise Reject('pin_shape')
   rel,digest=pair;canonical_path(rel)
   if rel in seen:raise Reject('duplicate_path')
   seen.add(rel)
   if type(digest) is not str or not re.fullmatch(r'[0-9a-f]{64}',digest):raise Reject('bad_pin')
  rootfd=open_absolute_root(dataset.root)
  try:
   records=[];identities=set()
   # Validate EVERY source before responding, including nonmatching sources.
   for rel,digest in pins:
    value,identity=pinned_read(rootfd,rel,digest)
    if identity in identities:raise Reject('duplicate_file_identity')
    identities.add(identity);records.append((rel,digest,value))
  finally:os.close(rootfd)
  matches=[];total=0
  for rel,digest,v in records:
   ok=True
   for t in q['where']:
    a=v[t['field']];b=t['value'];op=t['op']
    ok=ok and (a==b if op=='eq' else a>=b if op=='ge' else a<=b)
   if ok:
    matches.append({'path':rel,'sha256':digest,'values':{k:v[k] for k in q['select']}})
    if q['sum'] is not None:total+=v[q['sum']]
  if q['operation']=='lookup' and len(matches)!=1:return {'status':'NOT_FOUND' if not matches else 'AMBIGUOUS','provider_calls':0}
  out={'status':'OK','matches':matches,'count':len(matches),'provider_calls':0}
  if q['sum'] is not None:out['total']=total
  return out
 except Reject as x:return {'status':'REFUSED','reason':x.reason,'provider_calls':0}
 # Fail closed on unexpected type/value errors without exposing paths or data.
 except (TypeError,ValueError,AttributeError,KeyError,RecursionError,OverflowError,IndexError):return {'status':'REFUSED','reason':'malformed_request_or_dataset','provider_calls':0}
