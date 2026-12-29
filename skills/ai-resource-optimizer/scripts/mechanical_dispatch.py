"""Private exact read-only capability adapter. Registry & permission scope supplied by trusted caller, not model."""
import json,re
from dataclasses import dataclass
from mechanical_engine import AuthorizedDataset,route,strict_json,parse_query,Reject
MAX_ENVELOPE=16384
@dataclass(frozen=True)
class TrustedSession:
 registry:tuple
 allowed_ids:frozenset
 allow_semantic_marker:bool=False
def refusal(reason):return {'status':'REFUSED','reason':reason,'provider_calls':0}
def dispatch(raw,session):
 if type(raw) is not bytes or not 0<len(raw)<=MAX_ENVELOPE:return refusal('envelope_bound')
 if type(session) is not TrustedSession or type(session.registry) is not tuple or type(session.allowed_ids) is not frozenset or type(session.allow_semantic_marker) is not bool:return refusal('session_required')
 try:
  table={}
  for entry in session.registry:
   if type(entry) is not tuple or len(entry)!=2:return refusal('registry_shape')
   k,v=entry
   if type(k) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}',k) or k in table or type(v) is not AuthorizedDataset:return refusal('registry_invalid')
   table[k]=v
  if not all(type(k) is str and k in table for k in session.allowed_ids):return refusal('session_scope')
  req=strict_json(raw)
  if type(req) is not dict or set(req)!={'dataset_id','query'} or type(req['dataset_id']) is not str:return refusal('envelope_shape')
  ident=req['dataset_id']
  # Same generic denial for an existing but unauthorized dataset and unknown ID, before any file read.
  if ident not in session.allowed_ids or ident not in table:return refusal('dataset_not_authorized')
  body=json.dumps(req['query'],ensure_ascii=True,separators=(',',':')).encode()
  query=parse_query(body)
  if query['operation']=='semantic' and not session.allow_semantic_marker:return refusal('semantic_marker_not_authorized')
  return route(body,table[ident]) # no automatic provider or connector calls
 except Reject as e:return refusal(e.reason)
 except (ValueError,TypeError,RecursionError,UnicodeError,AttributeError):return refusal('malformed_envelope_or_session')
