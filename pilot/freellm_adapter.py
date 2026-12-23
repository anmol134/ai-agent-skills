"""Optional text-only FreeLLMAPI adapter with injected, host-owned transport.

The host owns credentials, target origin, I/O timeout and retries (disabled in
the callback). This module never opens a socket or receives the credential.
"""
from dataclasses import dataclass
import re
import sys
from pathlib import Path
import time
from threading import Lock

from boundary import ROUTE, _project_gateway, bound
from gateway_guard import inspect_trial
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/ai-resource-optimizer/scripts"))
from prompt_intelligence import METRICS, STAGES

DISCOVER = '/v1/models'
COMPLETE = '/v1/chat/completions'
ID = re.compile(r'[A-Za-z0-9_.:/-]{1,250}', re.ASCII)


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    headers: dict
    payload: dict | None
    timeout_seconds: float


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict
    payload: dict
    # A trusted transport must not follow redirects or populate these flags
    # from the completion body. Unknown evidence deliberately stays unknown.
    cache_hit: bool | None = None
    cache_disabled_confirmed: bool = False
    compression_off_confirmed: bool = False
    no_fallback_confirmed: bool = False


class ProtocolError(ValueError):
    pass


def _id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        return False
    final = value.rsplit('/',1)[-1].lower()
    return not final.startswith('auto') and final != 'fusion'


class Adapter:
    def __init__(self, transport, *, approved, timeout_seconds=15,
                 max_calls=1, max_output_tokens=256, clock=time.monotonic):
        if not callable(transport) or type(approved) is not dict or not 1<=len(approved)<=100:
            raise ValueError('trusted transport and approved model map required')
        if any(not _id(k) or type(v) is not str or not ROUTE.fullmatch(v) or not _id(v)
               for k,v in approved.items()):
            raise ValueError('explicit approved model and serving route required')
        if type(timeout_seconds) not in (int,float) or not 0.1<=timeout_seconds<=60:
            raise ValueError('invalid timeout')
        if type(max_calls) is not int or not 1<=max_calls<=100 or type(max_output_tokens) is not int or not 1<=max_output_tokens<=4096:
            raise ValueError('invalid explicit limits')
        self._transport, self._approved = transport, dict(approved)
        self._clock, self._timeout = clock, timeout_seconds
        self._remaining, self._output_cap = max_calls, max_output_tokens
        self._retry_until = 0
        self._discovered = None
        self._lock = Lock()

    def _send(self, method, path, payload):
        result = self._transport(Request(method, path,
            {'X-FreeLLM-Cache':'off','X-FreeLLM-Compress':'off'}, payload, self._timeout))
        if type(result) is not Response or type(result.status) is not int or not 100<=result.status<=599:
            raise ProtocolError('invalid transport result')
        if type(result.headers) is not dict or len(result.headers)>128:
            raise ProtocolError('invalid transport headers')
        if 300<=result.status<400:
            raise ProtocolError('redirect not allowed')
        return result

    def discover(self):
        if not self._lock.acquire(blocking=False):
            raise ProtocolError('adapter request already active')
        try:
            return self._discover()
        finally:
            self._lock.release()

    def _discover(self):
        self._discovered = None
        result = self._send('GET', DISCOVER, None)
        if result.status != 200 or type(result.payload) is not dict:
            raise ProtocolError('model discovery failed')
        rows=result.payload.get('data')
        if type(rows) is not list or len(rows)>5000:
            raise ProtocolError('invalid model catalog')
        ids=set()
        for row in rows:
            if type(row) is not dict or type(row.get('id')) is not str or not 1<=len(row['id'])<=250:
                raise ProtocolError('invalid model entry')
            if row['id'] in ids:
                raise ProtocolError('ambiguous model catalog')
            ids.add(row['id'])
        self._discovered=ids.intersection(self._approved)
        return tuple(sorted(self._discovered))

    def complete(self, model, prompt):
        if not self._lock.acquire(blocking=False):
            return self._unverified('adapter_busy')
        try:
            return self._complete(model, prompt)
        finally:
            self._lock.release()

    def _complete(self, model, prompt):
        if self._discovered is None or model not in self._discovered:
            raise ValueError('model must be discovered and approved explicitly')
        if type(prompt) is not str or not 1<=len(prompt)<=32768 or len(prompt.encode())>32768:
            raise ValueError('invalid prompt')
        if self._clock()<self._retry_until:
            return self._unverified('rate_limited')
        if not self._remaining:
            return self._unverified('call_budget_exhausted')
        self._remaining-=1
        try:
            response=self._send('POST', COMPLETE, {'model':model,'messages':[{'role':'user','content':prompt}],
                                                    'max_tokens':self._output_cap,'stream':False})
            return self._completed(model, response)
        except TimeoutError:
            return self._unverified('timeout', 'timeout')
        except (OSError, ValueError, TypeError, UnicodeError, KeyError, RecursionError):
            return self._unverified('invalid_or_failed_transport')

    @staticmethod
    def _unverified(reason, status='failed'):
        return {'reason':reason,'record':{'status':status,'measurement_basis':'unknown',
                                          'complete_accounting':False}}

    def _completed(self, model, response):
        rate = None
        if response.status==429:
            delays=[v for k,v in response.headers.items()
                    if isinstance(k,str) and k.lower()=='retry-after']
            if len(delays)==1 and type(delays[0]) is str and re.fullmatch(r'[0-9]{1,8}',delays[0]):
                rate=int(delays[0])
            self._retry_until=self._clock()+max(1, rate if rate is not None else 60)

        payload=response.payload
        if type(payload) is not dict:
            raise ProtocolError('invalid payload')
        usage=payload.get('usage')
        gateway=_project_gateway({'cache_disabled_confirmed':response.cache_disabled_confirmed,
           'compression_off_confirmed':response.compression_off_confirmed,
           'accounting_complete':type(usage) is dict,'attempts':[{'headers':response.headers,
            'http_status':response.status,'no_fallback_confirmed':response.no_fallback_confirmed,
            'cache_hit':response.cache_hit,'measurement_basis':'provider_reported','usage':usage}]})
        if gateway is None:
            raise ProtocolError('ambiguous telemetry')
        verdict=inspect_trial(self._approved[model],gateway['attempts'],
            cache_disabled_confirmed=gateway.get('cache_disabled_confirmed'),
            compression_off_confirmed=gateway.get('compression_off_confirmed'),
            accounting_complete=gateway.get('accounting_complete'))
        status='failed'
        raw=None
        if response.status==200:
            choices=payload.get('choices')
            if type(choices) is list and len(choices)==1 and type(choices[0]) is dict:
                message=choices[0].get('message')
                if (type(message) is dict and message.get('role')=='assistant' and not message.get('tool_calls')
                    and not message.get('function_call') and type(message.get('content')) is str):
                    raw=message['content']
                    bound(raw, max_bytes=65_536)
                    status='completed'
        if verdict['status'] != 'eligible_for_matched_comparison':
            status = 'failed'
        projected_usage = gateway['attempts'][0].get('usage', {})
        output_over_cap = projected_usage.get('completion_tokens',0)>self._output_cap
        if output_over_cap:
            status='failed'
            # Keep observed spend, but not as a clean matched run.
            verdict=dict(verdict,status='contaminated',issues=sorted(set(verdict['issues'])|{'output_budget_exceeded'}))
            gateway['accounting_complete']=False
        record={'status':status,'gateway':gateway,'measurement_basis':'unknown','complete_accounting':False}
        if raw is not None:
            record['raw_answer']=raw
        if verdict['gross_tokens'] is not None:
            st={name:{metric:0 for metric in METRICS} for name in STAGES}
            call=gateway['attempts'][0]['usage']
            st[STAGES[0]].update(input_tokens=call['prompt_tokens'],output_tokens=call['completion_tokens'],
                                 model_requests=1,cached_input_tokens=None,reasoning_output_tokens=None)
            record.update(stages=st,measurement_basis='provider_reported',complete_accounting=True)
        return {'reason':'rate_limited' if response.status==429 else verdict['status'],
                'retry_after_seconds':rate,'record':record,'verdict':verdict}
