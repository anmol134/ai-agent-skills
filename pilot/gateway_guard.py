"""Offline evidence gate for fixed-model FreeLLMAPI pilots; no network or secrets."""
from collections.abc import Mapping
import re


def inspect_trial(expected_route, attempts, *, cache_disabled_confirmed=False,
                  compression_off_confirmed=False, accounting_complete=False):
    """Inspect host-supplied metadata for every gateway call in one workflow.

    Evidence is not authenticated. Missing headers are unknown, not proof of no
    fallback or compression. A failed call remains a recorded trial outcome.
    """
    if not isinstance(expected_route, str) or not re.fullmatch(r'[^/\s]+/[^\s]+', expected_route) or expected_route.split('/',1)[1].lower().startswith('auto'):
        raise ValueError('explicit provider/model route required')
    if not isinstance(attempts, list) or not 1 <= len(attempts) <= 100:
        raise ValueError('expected 1–100 call records')
    issues=set(); unknown=set(); total=0; measured=True
    if cache_disabled_confirmed is not True: unknown.add('cache_isolation_unconfirmed')
    if compression_off_confirmed is not True: unknown.add('compression_isolation_unconfirmed')
    for call in attempts:
        if not isinstance(call, Mapping): raise ValueError('invalid call')
        headers=call.get('headers', {})
        if not isinstance(headers, Mapping): raise ValueError('invalid headers')
        h={}
        for k,v in headers.items():
            if not isinstance(k,str) or not isinstance(v,str): raise ValueError('invalid header')
            k=k.lower()
            if k in h: raise ValueError('ambiguous duplicate header')
            h[k]=v.strip()
        status=call.get('http_status')
        if type(status) is not int or not 100<=status<=599: raise ValueError('invalid HTTP status')
        route=h.get('x-routed-via')
        if route and route != expected_route: issues.add('model_switch')
        elif not route: unknown.add('served_route_missing')
        n=h.get('x-fallback-attempts')
        if n is not None:
            if not re.fullmatch(r'[0-9]{1,4}',n): unknown.add('invalid_fallback_count')
            elif int(n)>0: issues.add('gateway_fallback')
        elif call.get('no_fallback_confirmed') is not True: unknown.add('fallback_unconfirmed')
        if h.get('x-fallback-trail') or h.get('x-fallback-detail'): issues.add('gateway_fallback')
        mode=h.get('x-freellm-compress','').split(';',1)[0].strip().lower()
        if mode and mode!='off': issues.add('gateway_compression')
        if call.get('cache_hit') is True: issues.add('cache_hit')
        elif call.get('cache_hit') is not False: unknown.add('cache_result_unconfirmed')
        if not 200<=status<300: issues.add('gateway_call_failed')
        usage=call.get('usage')
        if (call.get('measurement_basis')!='provider_reported' or not isinstance(usage,Mapping)
            or any(type(usage.get(k)) is not int or usage[k]<0 for k in ('prompt_tokens','completion_tokens'))):
            measured=False
        else: total+=usage['prompt_tokens']+usage['completion_tokens']
    if accounting_complete is not True or issues.intersection({'gateway_fallback','gateway_call_failed'}): measured=False
    return {'status':'contaminated' if issues else ('unverified' if unknown else 'eligible_for_matched_comparison'),
            'issues':sorted(issues),'unknowns':sorted(unknown),'calls':len(attempts),
            'gross_tokens':total if measured else None,'allowance_savings':None,
            'note':'Caller-supplied evidence only. Preserve every failed/contaminated trial; do not silently replace it.'}
