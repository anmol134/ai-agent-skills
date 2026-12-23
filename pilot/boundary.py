"""Defensive JSON admission and telemetry projection; no execution."""
import json
import math
import re

REPORT_FIELDS = frozenset(('status', 'answer', 'raw_answer', 'measurement_basis',
                           'complete_accounting', 'stages', 'gateway'))
GATE_FIELDS = ('cache_disabled_confirmed', 'compression_off_confirmed', 'accounting_complete')
CALL_BOOL_FIELDS = ('no_fallback_confirmed', 'cache_hit')
ROUTE = re.compile(r'[A-Za-z0-9_.:-]{1,96}/[A-Za-z0-9_./:-]{1,160}', re.ASCII)
DIGITS = re.compile(r'[0-9]{1,4}', re.ASCII)


def bound(value, *, max_bytes=262_144):
    """Bound before encoding; structural types only, no user-defined codecs."""
    remaining = max_bytes
    stack = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        remaining -= 1
        if remaining < 0 or depth > 64:
            raise ValueError('JSON structure too large')
        t = type(item)
        if t is dict or t is list:
            if len(item) > min(18_000, remaining):
                raise ValueError('too many values')
            if t is dict:
                for key, child in item.items():
                    if type(key) is not str or len(key) > 256:
                        raise ValueError('invalid JSON key')
                    stack.extend(((key, depth + 1), (child, depth + 1)))
            else:
                stack.extend((child, depth + 1) for child in item)
        elif t is str:
            if len(item) > min(65_536, remaining):
                raise ValueError('string too large')
            remaining -= len(item.encode('utf-8'))
        elif t is int:
            if item.bit_length() > 1700:
                raise ValueError('integer too large')
        elif t is float:
            if not math.isfinite(item):
                raise ValueError('nonfinite JSON number')
        elif t is not bool and item is not None:
            raise ValueError('invalid JSON value')
    if remaining < 0:
        raise ValueError('JSON structure too large')


def read_json(path, *, max_bytes=8*1024*1024):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError('duplicate JSON key')
            result[k] = v
        return result

    def invalid(_):
        raise ValueError('nonfinite JSON number')

    with path.open('rb') as fh:
        raw = fh.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError('input too large')
    try:
        value = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
        bound(value, max_bytes=max_bytes)
        return value
    except (UnicodeError, RecursionError) as error:
        raise ValueError('invalid JSON input') from error


def _project_gateway(gateway):
    if type(gateway) is not dict or type(gateway.get('attempts')) is not list:
        return None
    calls = gateway['attempts']
    if not 1 <= len(calls) <= 100:
        return None
    result = {k: gateway[k] for k in GATE_FIELDS if type(gateway.get(k)) is bool}
    result['attempts'] = []
    for call in calls:
        if type(call) is not dict:
            return None
        source = call.get('headers', {})
        if type(source) is not dict or len(source) > 128:
            return None
        fields = {}
        seen = set()
        for key, value in source.items():
            if type(key) is not str or len(key) > 128:
                return None
            k = key.lower()
            if k in seen:
                return None
            seen.add(k)
            if k == 'x-routed-via' and type(value) is str and len(value) < 260 and ROUTE.fullmatch(value.strip()):
                fields[k] = value.strip()
            elif k == 'x-fallback-attempts':
                fields[k] = value.strip() if type(value) is str and len(value) < 16 and DIGITS.fullmatch(value.strip()) else 'invalid'
            elif k in ('x-fallback-detail', 'x-fallback-trail') and value:
                fields[k] = 'present'
            elif k == 'x-freellm-compress' and value:
                mode = value.split(';', 1)[0].strip().lower() if type(value) is str and len(value) < 200 else ''
                fields[k] = 'off' if mode == 'off' else 'non-off'
        out = {'headers': fields}
        for k in CALL_BOOL_FIELDS:
            if type(call.get(k)) is bool:
                out[k] = call[k]
        if type(call.get('http_status')) is int:
            out['http_status'] = call['http_status']
        if call.get('measurement_basis') == 'provider_reported':
            out['measurement_basis'] = 'provider_reported'
        usage = call.get('usage')
        if type(usage) is dict:
            out['usage'] = {k: usage[k] for k in ('prompt_tokens','completion_tokens')
                            if type(usage.get(k)) is int and 0 <= usage[k] <= 10**12}
        result['attempts'].append(out)
    return result


def admit_record(result):
    if type(result) is not dict or not result.keys() <= REPORT_FIELDS:
        raise ValueError('invalid executor record fields')
    if 'answer' in result and 'raw_answer' in result:
        raise ValueError('ambiguous executor answer')
    if 'gateway' in result:
        result = dict(result, gateway=_project_gateway(result['gateway']))
    if 'stages' in result:
        from prompt_intelligence import METRICS, STAGES
        stages = result['stages']
        if type(stages) is not dict or set(stages) != set(STAGES):
            raise ValueError('invalid stage accounting')
        clean = {}
        for stage, row in stages.items():
            if type(row) is not dict:
                raise ValueError('invalid stage')
            clean[stage] = {}
            for metric in METRICS:
                if metric in row:
                    v = row[metric]
                    if v is not None and (type(v) is not int or not 0 <= v <= 10**12):
                        raise ValueError('invalid metric')
                    clean[stage][metric] = v
        result = dict(result, stages=clean)
    if result.get('measurement_basis') not in (None, 'provider_reported', 'unknown', 'estimated'):
        raise ValueError('invalid measurement basis')
    if 'complete_accounting' in result and type(result['complete_accounting']) is not bool:
        raise ValueError('invalid accounting flag')
    bound(result)
    return result
