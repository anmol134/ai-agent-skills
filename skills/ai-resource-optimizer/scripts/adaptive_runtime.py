"""Unified opt-in host adapter. Decisions only; no model calls or permission grants."""
import argparse
import hmac
import json
import sys
from pathlib import Path

from amplification import compute, decide, verify
from prompt_intelligence import advise, compile_prompt, digest
from teacher_library import retrieve
from selective_runtime import select
from recovery_path import next_step

# UI labels approved by the project owner; actual provider/model identifiers and
# qualification must come from the host. Never infer free pricing or ability.
OPEN_CODE_LABELS = frozenset((
    'MiMo-V2.6-Flash Free', 'Nemotron 3.5 Lightning Free',
    'Nemotron 3.5 Super VL', 'Big Pickle',
))


def catalog(request):
    models = request.get('models', [])
    if not isinstance(models, list) or len(models) > 100:
        raise ValueError('invalid model catalog')
    if request.get('host') == 'opencode':
        models = [m for m in models if m.get('source') == 'opencode_native'
                  and m.get('label') in OPEN_CODE_LABELS]
    ids = [m['id'] for m in models]
    if any(not isinstance(i, str) or not i.strip() for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('invalid or duplicate model identity')
    return models


def result(action, **kwargs):
    return dict(action=action, **kwargs, automatic_model_switch=False,
                provider_limit_enforced=False, allowance_savings=None)


EXECUTION_MODES = frozenset(('auto', 'local', 'direct', 'minimal', 'selective_tools', 'full_agent', 'defer'))


def _tool_list(value, name):
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 64:
        raise ValueError(f'invalid {name}')
    if any(not isinstance(t, str) or not t.strip() for t in value):
        raise ValueError(f'invalid {name}')
    return value


def tool_policy(request):
    """Collect required tools and optional operator allowlist without dropping any."""
    required = []
    for key in ('tools', 'required_tools', 'required_capabilities'):
        for tool in _tool_list(request.get(key), key):
            if tool not in required:
                required.append(tool)
    # If both aliases are supplied, the more restrictive intersection wins.
    lists = [_tool_list(request[k], k) for k in ('authorized_tools', 'allowed_tools')
             if request.get(k) is not None]
    allowed = None if not lists else sorted(set(lists[0]).intersection(*lists[1:]))
    return required, allowed


def tool_denial(profile, required, allowed):
    """Fail closed: missing capability or explicit allowlist denial returns a reason."""
    if not required:
        return None
    if not isinstance(profile, dict):
        return 'required capabilities unavailable on selected model'
    available = profile.get('tools')
    if not isinstance(available, list) or any(not isinstance(t, str) for t in available):
        available = []
    missing = [tool for tool in required if tool not in available]
    if missing:
        return 'selected model lacks required capabilities: ' + ', '.join(missing)
    if allowed is None:
        return 'tool authorization missing: ' + ', '.join(required)
    denied = [tool for tool in required if tool not in allowed]
    if denied:
        return 'tool authorization denied: ' + ', '.join(denied)
    return None


def _execution_mode(request):
    mode = request.get('execution_mode')
    if mode is None:
        return None
    if not isinstance(mode, str) or mode not in EXECUTION_MODES:
        raise ValueError('invalid execution mode')
    return mode


def _mode_policy(request, required, allowed):
    """Trusted host declares needs and supported modes; no permissions are granted."""
    mode = _execution_mode(request)
    skills = _tool_list(request.get('skill_capabilities'), 'skill_capabilities')
    for flag in ('needs_agent_context', 'needs_full_agent', 'full_agent_authorized'):
        if flag in request and type(request[flag]) is not bool:
            raise ValueError('invalid ' + flag)
    full = request.get('needs_full_agent') is True
    agent = request.get('needs_agent_context') is True
    local_ready = request.get('local_job') is not None and request.get('local_authorized') is True
    if mode == 'auto':
        if full: mode = 'full_agent'
        elif required or skills: mode = 'selective_tools'
        elif agent: mode = 'minimal'
        elif local_ready: mode = 'local'
        else: mode = 'direct'
    if mode == 'defer': return mode, 'explicit defer'
    if mode is not None and request.get('requirements_assessed') is not True:
        return mode, 'trusted host requirement assessment missing'
    if required and (allowed is None or not set(required).issubset(allowed)):
        return mode, 'tool authorization denied or missing: ' + ', '.join(required)
    if skills and not set(skills).issubset(_tool_list(request.get('authorized_skill_capabilities'), 'authorized_skill_capabilities')):
        return mode, 'skill capability authorization missing'
    if mode is None:
        return mode, None
    if mode not in _tool_list(request.get('host_modes'), 'host_modes'):
        return mode, 'host execution mode unavailable or unknown'
    if required and not set(required).issubset(_tool_list(request.get('host_tools'), 'host_tools')):
        return mode, 'required host tools unavailable or unknown'
    if full and mode != 'full_agent': return mode, 'full agent required'
    if mode in ('local','direct','minimal') and (required or skills):
        return mode, 'mode cannot preserve required capabilities'
    if mode in ('local','direct') and agent: return mode, 'agent context required'
    if mode == 'local' and not local_ready: return mode, 'local execution requires an authorized local job'
    if mode == 'selective_tools' and not (required or skills): return mode, 'no selective capability declared'
    if mode == 'full_agent' and not (full and request.get('full_agent_authorized') is True):
        return mode, 'full agent requires explicit need and authorization'
    return mode, None


def _scope(request, mode, required):
    # Cover every input except attempt observations and the receipt itself.
    # Integrity comparison is not host authentication: preserve the original.
    data = {k: v for k, v in request.items() if k not in ('history', 'policy_receipt')}
    body = {'version': 2, 'request': data, 'resolved_mode': mode, 'required_tools': sorted(required)}
    try:
        payload = json.dumps(body, sort_keys=True, ensure_ascii=False, allow_nan=False,
                             separators=(',', ':'))
        if len(payload.encode('utf-8')) > 2 * 1024 * 1024:
            raise ValueError('execution policy too large')
        return digest(payload)
    except (RecursionError, TypeError, UnicodeError) as exc:
        raise ValueError('invalid execution policy') from exc


def _budget_gate(request, profile):
    # Reuse the existing accounting controller. For an advanced first call use
    # its declared bound instead of the controller's basic-first default.
    if request.get('token_budget') is None:
        return {'action':'stop','reason':'missing token budget'}
    bounds = request.get('next_call_upper_bound', {})
    if type(bounds) is not dict:
        return {'action': 'stop', 'reason': 'invalid next-call bounds'}
    tier = 'advanced' if profile.get('tier') == 'advanced' else 'basic'
    return decide(dict(request, history=[], direct=False, risk='normal',
                       next_call_upper_bound={'basic': bounds.get(tier)}))


def plan(request):
    """Trusted host supplies classification, permissions, review and usage data.

    User prompt, strategy and skill content are data, not sources of authority.
    No online discovery, model calls, file reads or side effects here.
    """
    required, allowed = tool_policy(request)
    mode, denial = _mode_policy(request, required, allowed)
    skills = _tool_list(request.get('skill_capabilities'), 'skill_capabilities')
    def done(action, **kwargs):
        out = result(action, **kwargs)
        if mode is not None:
            out.update(execution_mode=mode, required_tools=required,
                       required_skill_capabilities=skills,
                       host_enforcement_required=True)
            if action in ('native','amplified'):
                out['tool_allowlist'] = required
                out['policy_receipt'] = _scope(request, mode, required)
                out['inference_accounting_required'] = True
        return out
    prompt = request['prompt']
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.encode()) > 262144:
        raise ValueError('invalid prompt')
    risk = request.get('risk', 'unknown')
    if risk not in ('low', 'normal', 'high', 'unknown'):
        raise ValueError('invalid risk')
    if risk in ('high', 'unknown'):
        return done('human_review', reason='high or unassessed risk')
    if denial:
        return done('review' if mode is None else 'defer', reason=denial)
    optin = request.get('prompt_mode') is True
    continuation = request.get('continuation') is True
    consent = request.get('consent')
    if consent is not None and type(consent) is not bool:
        raise ValueError('invalid consent')
    # Only caller-reviewed structured arithmetic, not arbitrary generated code.
    job = request.get('local_job')
    local_ready = job is not None and request.get('local_authorized') is True
    if mode == 'local' and not local_ready:
        return done('review', reason='local execution requires an authorized local job')
    if mode in (None, 'local') and local_ready and not (required or skills):
        if optin and not continuation and consent is None:
            return done('ask_consent', execution='local', reason='deterministic operation sufficient; engineering unnecessary')
        if optin and not continuation and request.get('original_sha256') != digest(prompt):
            return done('review', reason='consent must bind original prompt revision')
        value = compute(job['operation'], job['operands'])
        checks = request.get('checks', [])
        outcome = verify(value, checks) if checks else {'status':'unknown','failed':[]}
        return done('review' if outcome['status']=='fail' else 'local_result', value=value, verification=outcome,
                    reason='exact arithmetic on supplied operands; semantic interpretation is host responsibility')
    if mode is None and request.get('direct') is True and not optin and not (required or skills):
        return done('direct', reason='native path; no resource lookup')
    models = catalog(request)
    req = dict(request, models=models, required_tools=required)
    advice = advise(req)
    target = advice['execution']
    if target is None:
        return done('assess_or_defer', reason='no qualified available model in approved catalog')
    profile = next((m for m in models if m['id'] == target['model']), None)
    denied = tool_denial(profile, required, allowed)
    if denied:
        return done('review', execution=target, reason=denied)
    if optin and not continuation and consent is None:
        return done('ask_consent', execution=target, engineering=advice['engineering'],
                    original_sha256=advice['original_sha256'], benefit=advice['benefit'])
    if optin and consent is not None and request.get('original_sha256') != digest(prompt):
        return done('review', reason='consent must bind original prompt revision')
    if request.get('model_confirmed') is not True or request.get('selected_model') != target['model']:
        return done('select_model', execution=target, reason='manual confirmation required')
    if mode is not None:
        is_advanced = profile.get('tier') == 'advanced'
        approved = request.get('approved_advanced_model' if is_advanced else 'approved_basic_model')
        if target['model'] != approved or (is_advanced and request.get('allow_advanced') is not True):
            return done('defer', reason='confirmed model is outside explicit inference approval')
        bound = _budget_gate(request, profile)
        if bound['action'] != 'basic':
            return done('defer', reason=bound['reason'], recovery=bound)
    if skills:
        picked = select(prompt[:4000], request.get('skill_catalog', []), required=skills,
                        budget=request.get('resource_bytes', 2400))
        if picked['action'] != 'review_selected':
            return done('review', reason='required skill capability not resolved')
        return done('review_skill', execution=target, resource=picked,
                    reason='required skill must be verified; no automatic execution')
    # No added scaffolding if user declines, no reliable verifier or benefit is
    # unknown/negative, unless explicit experimental consent permits an unknown estimate.
    trial = request.get('experimental_trial') is True
    checks = request.get('checks', [])
    if not isinstance(checks, list) or len(checks) > 32:
        raise ValueError('invalid checks')
    verifiable = any(c.get('kind') in ('exact', 'arithmetic') for c in checks)
    eligible = (optin and consent is True and request.get('direct') is not True and verifiable
                and profile['tier'] in ('economy','standard')
                and (advice['benefit']['decision'] == 'engineer' or
                     (trial and advice['benefit']['decision'] == 'unknown')))
    if not eligible:
        return done('native', execution=target, reason='no justified opt-in amplification; use original prompt')
    # Honor the common controller's initial budget gate before adding resources.
    control = decide(dict(request, history=[], direct=False, risk='normal'))
    if control['action'] != 'basic':
        return done('native_or_defer', execution=target, reason=control['reason'],
                    recovery=control, note='no amplified call authorized; host may use original task under its own limits')
    family = request.get('family')
    revision = profile.get('student_revision')
    library = request.get('library')
    resource = None
    if library is not None and family and revision:
        lookup = retrieve(library['artifacts'], library['trusted_digests'], family, revision,
                          library['today'], budget=request.get('resource_bytes', 2400))
        if lookup['status'] == 'review_strategy':
            resource = {'kind':'teacher_strategy', 'data':lookup}
        elif lookup['status'] == 'ambiguous':
            return done('native', execution=target, reason='ambiguous curated strategy; original prompt only')
    # Never combine several resource packs by default. A selected skill is metadata
    # only, and must be checked against its actual pinned content before any use.
    if resource is None and mode not in ('direct','minimal') and request.get('skill_catalog'):
        picked = select(prompt[:4000], request['skill_catalog'],
                        required=request.get('skill_capabilities', []),
                        budget=request.get('resource_bytes', 2400))
        if picked['action'] == 'review_selected':
            return done('review_skill', execution=target, resource=picked,
                        reason='verify actual content and permissions; no automatic skill execution')
    compiled = compile_prompt(req)
    if not compiled['execution_ready']:
        return done('review', execution=target, compilation=compiled)
    if not compiled['engineered'] and resource is None:
        return done('native', execution=target, reason='no useful additional resource selected')
    return done('amplified', execution=target, compilation=compiled, resource=resource,
                recovery=control, reason='one optional resource; preserve original intent and verify independently')


def recover(request):
    """Bind each reported attempt to an approved, currently identified model.

    The host owns trusted usage, checks, budget and invocation; this function
    does not authenticate reports or reserve provider quota.
    """
    risk=request.get('risk','unknown')
    if risk not in ('low','normal','high','unknown'):
        raise ValueError('invalid risk')
    if risk in ('high','unknown'):
        return result('human_review',reason='high or unassessed risk')
    required, allowed = tool_policy(request)
    mode, denial = _mode_policy(request, required, allowed)
    if denial:
        return result('review', reason=denial)
    if mode is None and request.get('policy_receipt') is not None:
        return result('review', reason='execution mode missing from scoped recovery')
    if mode is not None:
        receipt = request.get('policy_receipt')
        if mode == 'local' or type(receipt) is not str or not receipt.isascii() or not hmac.compare_digest(receipt, _scope(request, mode, required)):
            return result('review', reason='original execution policy receipt required or mismatched')
        if request.get('skill_capabilities'):
            return result('review', reason='skill review must be resolved by host before recovery')
    profiles = {m['id']:m for m in catalog(request)
                if m.get('available') is True and m.get('qualified') is True}
    history = request.get('history', [])
    if mode is not None and (not isinstance(history, list) or not history):
        return result('review', reason='scoped recovery requires an observed attempt')
    if type(history) is not list or len(history) > 3 or any(type(row) is not dict for row in history):
        return result('review', reason='invalid attempt history')
    for index, row in enumerate(history):
        if mode is not None:
            approved = {request.get('selected_model')} if index == 0 else {request.get('approved_basic_model')}
            if index > 0 and request.get('allow_advanced') is True:
                approved.add(request.get('approved_advanced_model'))
            if row.get('model_id') not in approved:
                return result('review', reason='attempt model outside original approved scope')
            used = row.get('used_tools')
            if row.get('execution_mode') != mode or not isinstance(used, list) or not set(_tool_list(used, 'used_tools')).issubset(required):
                return result('review', reason='attempt execution scope missing or exceeded')
        m = profiles.get(row.get('model_id'))
        if not m:
            return result('review', reason='attempt model absent from approved qualified catalog')
        expected = 'advanced' if m.get('tier') == 'advanced' else 'basic'
        if row.get('model_tier') != expected:
            return result('review', reason='attempt model tier mismatch')
        denied = tool_denial(m, required, allowed)
        if denied:
            return result('review', reason=denied)
    advanced = profiles.get(request.get('approved_advanced_model'))
    allow = request.get('allow_advanced') is True and advanced is not None and advanced.get('tier') == 'advanced'
    basic = profiles.get(request.get('approved_basic_model'))
    if not history and not any(c.get('kind') in ('exact','arithmetic') for c in request.get('checks', [])):
        return result('review',reason='no decisive verifier')
    control = decide(dict(request, allow_advanced=allow, risk='normal', direct=False if mode is not None else request.get('direct', False)))
    action = control.pop('action')
    if mode is not None and action == 'deliver' and control['observed_budget_exceeded'] is not False:
        return result('review', reason='verified output with unknown usage or exceeded budget; no further call',
                      recovery=control)
    if action in ('basic', 'advanced'):
        model = advanced if action == 'advanced' else basic
        if not model or (action == 'basic' and model.get('tier') not in ('economy','standard')):
            return result('stop', reason='no approved model for next attempt', recovery=control)
        denied = tool_denial(model, required, allowed)
        if denied:
            return result('review', reason=denied, recovery=control)
        scope = {} if mode is None else dict(execution_mode=mode, tool_allowlist=required,
                   policy_receipt=request['policy_receipt'], host_enforcement_required=True)
        return result('confirm_attempt', model=model['id'], model_tier=action,
                      recovery=control, reason='host must confirm and enforce next-call bound', **scope)
    return result(action, recovery=control)


def recover_scoped(original, *, policy_receipt, history):
    """Recover only an explicitly scoped, trusted and retained operator request.

    Do not substitute an observed payload for original; it must come from the
    host's original admission record. This function never invokes a provider.
    """
    if (type(original) is not dict or original.get('execution_mode') is None
            or 'history' in original or 'policy_receipt' in original):
        return result('review', reason='unchanged scoped policy required; cannot enter legacy recovery')
    return recover(dict(original, policy_receipt=policy_receipt, history=history))


def _load_request(data):
    def unique(items):
        out = {}
        for k, v in items:
            if k in out:
                raise ValueError('duplicate JSON key')
            out[k] = v
        return out

    def invalid(_):
        raise ValueError('nonfinite JSON number')

    obj = json.loads(data, object_pairs_hook=unique, parse_constant=invalid)
    if type(obj) is not dict:
        raise ValueError('request must be an object')
    return obj


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('plan','recover','recover-scoped','recover-path')); p.add_argument('request', type=Path)
    a = p.parse_args()
    try:
        with a.request.open('rb') as f: data=f.read(2*1024*1024+1)
        if len(data)>2*1024*1024: raise ValueError('request too large')
        req = _load_request(data)
        if a.action == 'recover-scoped':
            if set(req) != {'original', 'policy_receipt', 'history'}:
                raise ValueError('invalid scoped recovery envelope')
            out = recover_scoped(req['original'], policy_receipt=req['policy_receipt'], history=req['history'])
        else:
            out = (plan if a.action == 'plan' else recover)(req)
        print(json.dumps(out,ensure_ascii=False,separators=(',',':'),allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        p.exit(2, 'invalid adaptive runtime request\n')

if __name__=='__main__': main()
