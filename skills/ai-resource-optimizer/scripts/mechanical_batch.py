"""Batch source-pinned release inventory queries; no model, no writes."""
import hashlib,re
from mechanical_engine import AuthorizedDataset,parse_query,Reject
from mechanical_dispatch import TrustedSession,dispatch
from mechanical_inventory import Inventory,enc,refusal
def _capture(inv):
 if type(inv) is not Inventory or type(inv.registry) is not tuple or type(inv.expected_codes) is not frozenset or type(inv.allowed_shards) is not frozenset:raise Reject('trusted_inventory_required')
 if not 1<=len(inv.registry)<=64 or not 1<=len(inv.expected_codes)<=2560:raise Reject('inventory_bound')
 ids=set();pins={}
 for shard,ds in inv.registry:
  if type(shard) is not str or shard in ids or type(ds) is not AuthorizedDataset or type(ds.pins) is not tuple:raise Reject('duplicate_or_invalid_shard')
  ids.add(shard)
  for rel,h in ds.pins:
   m=re.fullmatch(r'records/([a-f0-9]{64})\.json',rel)
   if not m or m.group(1) in pins:raise Reject('duplicate_or_invalid_record')
   pins[m.group(1)]=(shard,rel,h)
 if ids!=inv.allowed_shards or set(pins)!=inv.expected_codes:raise Reject('incomplete_or_unauthorized_inventory')
 sess=TrustedSession(inv.registry,inv.allowed_shards,False)
 q={'version':1,'operation':'filter','where':[{'field':'approved','op':'eq','value':True}],'select':['code','amount','kind','approved','region'],'sum':'amount'}
 rows={}
 for shard,ds in inv.registry:
  result=dispatch(enc({'dataset_id':shard,'query':q}),sess)
  if result.get('status')!='OK' or result.get('provider_calls')!=0 or result.get('count')!=len(ds.pins):raise Reject('shard_not_complete')
  for m in result['matches']:
   c=m['values']['code']
   if c in rows or pins.get(c)!=(shard,m['path'],m['sha256']):raise Reject('identity_or_hash_mismatch')
   rows[c]=m['values']
 if set(rows)!=inv.expected_codes:raise Reject('inventory_coverage')
 return rows
def execute_batch(inv,queries):
 """All queries prevalidated; exact pinned corpus captured and rechecked before result.
 Caller controls immutable catalogue. No partial rows are returned after a failure.
 """
 try:
  if type(queries) is not list or not 1<=len(queries)<=128:return refusal('query_count_bound')
  for where in queries:
   parse_query(enc({'version':1,'operation':'filter','where':where,'select':['code','amount','kind','approved','region'],'sum':'amount'}))
  rows=_capture(inv)
  result=[]
  for where in queries:
   selected=[]
   for code,row in rows.items():
    ok=True
    for t in where:
     a,b=row[t['field']],t['value']
     op=t['op'];ok=ok and (a==b if op=='eq' else a>=b if op=='ge' else a<=b)
    if ok:selected.append(code)
   selected.sort()
   result.append({'count':len(selected),'total':sum(rows[c]['amount'] for c in selected),'codes_sha256':hashlib.sha256(enc(selected)).hexdigest()})
  if rows!=_capture(inv):return refusal('source_changed')
  return {'status':'OK','records':len(rows),'results':result,'provider_calls':0}
 except Reject as e:return refusal(e.reason)
 except (ValueError,TypeError,AttributeError,KeyError,RecursionError,UnicodeError):return refusal('invalid_or_unverified_request')
