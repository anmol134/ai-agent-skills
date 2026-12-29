"""Trusted multi-shard mechanical release audit. Local authorized corpus only."""
from dataclasses import dataclass
from pathlib import Path
import json,re
from mechanical_engine import AuthorizedDataset,parse_query,Reject
from mechanical_dispatch import TrustedSession,dispatch
def enc(v):return json.dumps(v,sort_keys=True,separators=(',',':')).encode()
@dataclass(frozen=True)
class Inventory:
 registry:tuple  # tuple[(shard_id, AuthorizedDataset)] trusted caller
 expected_codes:frozenset  # exact scope from independently verified source catalogue
 allowed_shards:frozenset
def refusal(reason):return {'status':'HOLD','reason':reason,'provider_calls':0}
def execute(inv,where):
 if type(inv) is not Inventory or type(inv.registry) is not tuple or type(inv.expected_codes) is not frozenset or type(inv.allowed_shards) is not frozenset:return refusal('trusted_inventory_required')
 if not 1<=len(inv.registry)<=64 or not 1<=len(inv.expected_codes)<=2560:return refusal('inventory_bound')
 try:
  ids=set();codes=set()
  for k,ds in inv.registry:
   if type(k) is not str or k in ids or type(ds) is not AuthorizedDataset:return refusal('duplicate_or_invalid_shard')
   ids.add(k)
   for rel,h in ds.pins:
    m=re.fullmatch(r'records/([a-f0-9]{64})\.json',rel)
    if not m or m.group(1) in codes:return refusal('duplicate_or_invalid_record')
    codes.add(m.group(1))
  if ids!=inv.allowed_shards or codes!=inv.expected_codes:return refusal('incomplete_or_unauthorized_inventory')
  q={'version':1,'operation':'filter','where':where,'select':['code','amount','kind','approved','region'],'sum':'amount'}
  parse_query(enc(q))
  session=TrustedSession(inv.registry,inv.allowed_shards,False)
  total=0;matches=[];seen=set()
  for k,ds in inv.registry:
   # All actual audited rows originate from checksum-verified archives and approved=true.
   check={'version':1,'operation':'filter','where':[{'field':'approved','op':'eq','value':True}],'select':['code','amount','kind','approved','region'],'sum':'amount'}
   r=dispatch(enc({'dataset_id':k,'query':check}),session)
   if r.get('status')!='OK' or r.get('provider_calls')!=0 or r.get('count')!=len(ds.pins):return refusal('shard_not_complete')
   expected={f'records/{c}.json':h for rel,h in ds.pins for c in [rel[8:-5]]}
   for m in r['matches']:
    c=m['values']['code']
    if c in seen or m['path']!=f'records/{c}.json' or expected.get(m['path'])!=m['sha256']:return refusal('identity_or_hash_mismatch')
    seen.add(c)
   out=dispatch(enc({'dataset_id':k,'query':q}),session)
   if out.get('status')!='OK' or out.get('provider_calls')!=0:return refusal('query_source_refused')
   for m in out['matches']:
    if m['values']['code'] not in seen:return refusal('unexpected_match')
    matches.append(m['values']['code'])
   total+=out['total']
  if seen!=inv.expected_codes or len(set(matches))!=len(matches):return refusal('inventory_coverage')
  return {'status':'OK','count':len(matches),'total':total,'codes':sorted(matches),'provider_calls':0}
 except (Reject,ValueError,TypeError,AttributeError,KeyError):return refusal('invalid_or_unverified_request')
