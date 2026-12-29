"""Private mechanical-result guard. Caller and local process are trusted; model text is NOT.
No model/provider calls, credentials, external actions or arbitrary source paths.
Receipts authenticate the internal process boundary only, not a hostile host or remote transcript.
"""
from dataclasses import dataclass
from typing import Optional
import hashlib,hmac,json,re,secrets,time,threading
from mechanical_dispatch import TrustedSession,dispatch
from mechanical_engine import strict_json
def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode()
def digest(b):return hashlib.sha256(b).hexdigest()
@dataclass(frozen=True)
class AuthorizedMechanicalRequest:
    dataset_id:str
    tool_key:str
    query_bytes:bytes
    allow_direct_recovery:bool=False
@dataclass(frozen=True)
class HostReceipt:
    payload:bytes
    mac:str
class Guard:
    def __init__(self, request, session, clock=time.monotonic, ttl=60):
        if type(request) is not AuthorizedMechanicalRequest or type(session) is not TrustedSession:raise ValueError('trusted scope required')
        if type(request.dataset_id) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}',request.dataset_id):raise ValueError('dataset')
        if type(request.tool_key) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}',request.tool_key):raise ValueError('key')
        if type(request.allow_direct_recovery) is not bool or request.dataset_id not in session.allowed_ids:raise ValueError('scope')
        if type(request.query_bytes) is not bytes or not 0<len(request.query_bytes)<=8192:raise ValueError('query')
        q=strict_json(request.query_bytes)
        if type(q) is not dict or q.get('operation') not in ('lookup','filter'):raise ValueError('mechanical only')
        if q.get('select')!=['amount']:raise ValueError('amount only')
        if q['operation']=='filter' and q.get('sum')!='amount':raise ValueError('sum-only filter')
        if q['operation']=='lookup' and q.get('sum') is not None:raise ValueError('lookup only')
        if type(ttl) is not int or not 1<=ttl<=600:raise ValueError('ttl')
        self.request=request;self.session=session;self.clock=clock;self.deadline=clock()+ttl
        self._secret=secrets.token_bytes(32);self._invocation=secrets.token_hex(16)
        self._request_digest=digest(canonical({'dataset':request.dataset_id,'key':request.tool_key,'query':q}))
        self._attempts=0;self._poison=False;self._closed=False;self._issued=None;self._lock=threading.RLock()
    def _alive(self):return not self._closed and self.clock()<self.deadline
    def _compute(self):
        raw=canonical({'dataset_id':self.request.dataset_id,'query':strict_json(self.request.query_bytes)})
        r=dispatch(raw,self.session)
        if r.get('status')!='OK' or r.get('provider_calls')!=0:return None
        if strict_json(self.request.query_bytes)['operation']=='lookup':
            if r.get('count')!=1 or len(r.get('matches',[]))!=1:return None
            value=r['matches'][0]['values']['amount']
        else:value=r['total']
        if type(value) is not int:return None
        matches=[{'path':m['path'],'sha256':m['sha256'],'values':m['values']} for m in r['matches']]
        return value,digest(canonical(matches))
    def _issue(self,value,evidence):
        b=canonical({'version':1,'invocation':self._invocation,'request_sha256':self._request_digest,'amount':value,'evidence_sha256':evidence})
        return HostReceipt(b,hmac.new(self._secret,b,hashlib.sha256).hexdigest())
    def tool_callback(self, supplied_key):
        """Callable by provider adapter. Never returns internal receipt, only amount or refusal."""
        with self._lock:return self._callback_locked(supplied_key)
    def _callback_locked(self,supplied_key):
        self._attempts+=1
        if not self._alive() or self._attempts!=1 or type(supplied_key) is not str or supplied_key!=self.request.tool_key:
            self._poison=True;return {'status':'REFUSED'}
        result=self._compute()
        if result is None:self._poison=True;return {'status':'REFUSED'}
        self._issued=self._issue(*result)
        return {'amount':result[0]}
    def host_receipt(self):
        """Trusted host instrumentation ONLY; never include in model-visible tool result."""
        with self._lock:return self._issued
    def finalize(self, model_text, *, tool_calls,tool_outputs,receipt):
        """Provider counts must come from trusted adapter, not model-generated text.
        Exact model copy is separate from any recovered mechanical result.
        """
        with self._lock:return self._finalize_locked(model_text,tool_calls,tool_outputs,receipt)
    def _finalize_locked(self,model_text,tool_calls,tool_outputs,receipt):
        def hold(reason):return {'status':'HOLD','reason':reason,'model_verified':False,'provider_calls_added':0}
        if not self._alive():return hold('expired_or_replayed')
        self._closed=True
        if self._poison:return hold('invalid_or_duplicate_callback')
        if type(tool_calls) is not int or type(tool_outputs) is not int or tool_calls<0 or tool_outputs<0:return hold('invalid_trace')
        if tool_calls==tool_outputs==0 and self._attempts==0 and receipt is None and self._issued is None:
            if not self.request.allow_direct_recovery:return hold('missing_tool')
            result=self._compute()
            if result is None:return hold('source_unverified')
            return {'status':'RECOVERED_HOST','reason':'missing_tool','amount':result[0],'model_verified':False,'provider_calls_added':0}
        if tool_calls!=1 or tool_outputs!=1 or self._attempts!=1:return hold('trace_mismatch')
        if type(receipt) is not HostReceipt or self._issued is None:return hold('missing_host_receipt')
        if type(receipt.payload) is not bytes or len(receipt.payload)>2048 or type(receipt.mac) is not str or not re.fullmatch('[0-9a-f]{64}',receipt.mac):return hold('receipt_shape')
        if not hmac.compare_digest(receipt.mac,hmac.new(self._secret,receipt.payload,hashlib.sha256).hexdigest()) or receipt!=self._issued:return hold('receipt_invalid')
        result=self._compute()
        if result is None:return hold('source_unverified')
        expected=self._issue(*result)
        if expected!=receipt:return hold('source_changed')
        if type(model_text) is str and len(model_text)<=64 and model_text.strip()==str(result[0]):
            return {'status':'VERIFIED_MODEL_COPY','amount':result[0],'model_verified':True,'provider_calls_added':0}
        if self.request.allow_direct_recovery:
            return {'status':'RECOVERED_HOST','reason':'model_mismatch','amount':result[0],'model_verified':False,'provider_calls_added':0}
        return hold('model_mismatch')
