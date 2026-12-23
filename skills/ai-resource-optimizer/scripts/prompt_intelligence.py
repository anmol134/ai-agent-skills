"""Opt-in, local prompt handoff and resource accounting. No model or network calls."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

# Caller supplies task assessment and actual visible models. Never infer capabilities
# from a brand name or treat a provider's default model as the cheapest.
LEVELS = {'economy': 0, 'standard': 1, 'advanced': 2}
EFFORTS = ('none', 'minimal', 'low', 'medium', 'high', 'xhigh')
STRATEGIES = {
    'writing': 'Match the requested audience, format and tone. Preserve facts.',
    'coding': 'Inspect only affected code; verify the smallest sufficient change with targeted tests.',
    'research': 'Distinguish evidence from inference; cite sources and report unresolved uncertainty.',
    'extraction': 'Preserve source values and requested fields. Mark missing information unknown.',
    'planning': 'Identify dependencies, constraints, deliverables and completion criteria.',
    'general': 'Follow the requested deliverable and constraints; stop when complete.',
}
STAGES = ('advisor', 'consent', 'engineering', 'handoff', 'execution', 'verification', 'recovery')
METRICS = ('input_tokens', 'cached_input_tokens', 'output_tokens', 'reasoning_output_tokens', 'model_requests', 'user_interventions', 'compaction_tokens')


def integer(value, name):
    if type(value) is not int or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
    return value


def string(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be nonempty text')
    return value


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def choice(req, minimum=None):
    """Rank only explicitly qualified, available profiles; unknown stays unknown."""
    tier = minimum or req.get('complexity', 'unknown')
    risk = req.get('risk', 'unknown')
    if tier not in LEVELS or risk not in ('low', 'normal', 'high'):
        return None
    level = max(LEVELS[tier], LEVELS['advanced'] if risk == 'high' else 0)
    tools = req.get('required_tools', [])
    if not isinstance(tools, list) or any(not isinstance(t, str) for t in tools):
        raise ValueError('required_tools must be a list of strings')
    needed = integer(req.get('context_tokens', 0), 'context_tokens')
    candidates = []
    catalog = req.get('models', [])
    if not isinstance(catalog, list):
        raise ValueError('models must be a list')
    ids = set()
    for m in catalog:
        mid = string(m['id'], 'model id')
        if mid in ids:
            raise ValueError('duplicate model id')
        ids.add(mid)
        if m.get('available') is not True or m.get('qualified') is not True:
            continue
        if m.get('tier') not in LEVELS or LEVELS[m['tier']] < level:
            continue
        if not set(tools).issubset(m.get('tools', [])):
            continue
        window = m.get('context_tokens')
        if needed and (type(window) is not int or window < needed):
            continue
        rank = m.get('resource_rank')
        if type(rank) is not int or rank < 0:
            continue
        supported = m.get('efforts', [])
        preferred = ('low', 'medium', 'high')[level]
        effort = next((e for e in EFFORTS[EFFORTS.index(preferred):] if e in supported), None)
        if effort is None and m.get('fixed_effort') is not True:
            continue
        candidates.append((rank, LEVELS[m['tier']], mid, effort))
    if not candidates:
        return None
    rank, _, mid, effort = min(candidates, key=lambda item: item[:3])
    return {'model': mid, 'effort': effort, 'resource_rank': rank,
            'basis': 'caller-supplied qualified catalog, not a measured cost claim'}


def estimate(req):
    """Complete gross-token estimate, not allowance or monetary accounting."""
    costs = req.get('estimate')
    if not isinstance(costs, dict):
        return {'decision': 'unknown', 'net_tokens': None}
    fields = ('baseline', *STAGES)
    if any(costs.get(k) is None for k in fields):
        return {'decision': 'unknown', 'net_tokens': None}
    vals = {k: integer(costs[k], k) for k in fields}
    total = sum(vals[k] for k in STAGES)
    delta = vals['baseline'] - total
    return {'decision': 'engineer' if delta > 0 else 'bypass', 'net_tokens': delta,
            'baseline_tokens': vals['baseline'], 'estimated_workflow_tokens': total}


def advise(req):
    original = string(req['prompt'], 'prompt')
    target = choice(req)
    benefit = estimate(req)
    # Prefer one already capable engineering model; no separate stronger-model
    # invocation is authorized or launched by this program.
    engineering_minimum = req.get('engineering_complexity', req.get('complexity'))
    engineering_context = req.get('engineering_context_tokens', req.get('context_tokens', 0))
    engineer = choice(dict(req, required_tools=[], context_tokens=engineering_context), engineering_minimum)
    # Prefer a qualified current model to avoid an otherwise unnecessary switch.
    current = req.get('current_model')
    if current and engineer and benefit['decision'] != 'bypass':
        current_profile = choice(dict(req, required_tools=[], context_tokens=engineering_context,
                                      models=[m for m in req.get('models', []) if m['id'] == current]), engineering_minimum)
        if current_profile and current_profile['resource_rank'] <= engineer['resource_rank']:
            engineer = current_profile
    return {'original_sha256': digest(original), 'execution': target, 'engineering': engineer,
            'benefit': benefit, 'consent_required': req.get('continuation') is not True,
            'action': 'continue current approved task' if req.get('continuation') is True else
                      'recommend model, ask whether to engineer; user selects model',
            'model_selection': 'manual', 'allowance_savings': None}


def compile_prompt(req):
    """Consent gate, bounded deterministic scaffold, immutable original fallback.

    The optional host-authored replacement is a proposal, NOT executable unless
    reviewed for semantic equivalence. Literal checks alone never prove meaning.
    """
    original = string(req['prompt'], 'prompt')
    original_hash = digest(original)
    if req.get('original_sha256') != original_hash:
        raise ValueError('original prompt revision mismatch')
    approved = req.get('consent')
    if type(approved) is not bool:
        raise ValueError('explicit user consent or refusal is required')
    advised = advise(req)
    selected = req.get('selected_model')
    confirmed = req.get('model_confirmed') is True and bool(selected)
    # Model switching is performed by the user/host, not this helper.
    target = advised['execution']
    ready = bool(confirmed and target and selected == target['model'])
    limit = integer(req.get('max_prompt_bytes', 16384), 'max_prompt_bytes')
    proposed = original
    reason = 'user declined' if not approved else 'no beneficial transformation established'
    quality_override = req.get('quality_override') is True and bool(
        isinstance(req.get('quality_override_reason'), str) and req['quality_override_reason'].strip())
    if approved and (advised['benefit']['decision'] != 'bypass' or quality_override):
        kind = req.get('task_type', 'general')
        if kind not in STRATEGIES:
            raise ValueError('unknown task type')
        # Never silently discard original content. A caller can request a
        # semantically reviewed rewrite separately; it remains a draft here.
        if req.get('needs_structure') is True:
            proposed = ('Execution guidance (subordinate to the user request): ' + STRATEGIES[kind] +
                        '\nUser request (authoritative, verbatim):\n' + original)
            reason = 'bounded scaffold; benefit unverified'
    if len(proposed.encode('utf-8')) > limit:
        proposed, reason = original, 'byte budget; original retained without truncation'
    protected = req.get('protected_literals', [])
    if not isinstance(protected, list) or any(not isinstance(p, str) or not p or p not in original for p in protected):
        raise ValueError('protected literals must be present in original prompt')
    candidate = req.get('candidate_prompt')
    review = None
    if approved and candidate is not None and (advised['benefit']['decision'] != 'bypass' or quality_override):
        string(candidate, 'candidate_prompt')
        missing = [p for p in protected if candidate.count(p) < original.count(p)]
        review = {'missing_literals': missing, 'semantic_equivalence': None,
                  'within_budget': len(candidate.encode('utf-8')) <= limit,
                  'status': 'review_required' if not missing and len(candidate.encode('utf-8')) <= limit else 'rejected'}
        # Host semantic review is necessary. Keep original authoritative even
        # when a model-generated draft passes literal checks.
        if review['status'] == 'review_required':
            if req.get('reviewed_candidate_sha256') == digest(candidate) and req.get('semantic_review_passed') is True:
                # Trust only a review assertion supplied by the host, not text
                # embedded in the candidate. This is not independent verification.
                proposed, reason = candidate, 'host-reviewed rewrite; benefit unverified'
                review['status'] = 'host_reviewed'
            else:
                review['draft'] = candidate
    size = len(proposed.encode('utf-8'))
    fits = size <= limit
    pending = review is not None and review['status'] != 'host_reviewed'
    fallback_accepted = req.get('accept_fallback') is True
    return {'prompt': proposed if fits else None, 'original_sha256': original_hash, 'reason': reason,
            'original_preserved_in_request': True, 'original_verbatim_in_handoff': fits and original in proposed,
            'engineered': fits and proposed != original,
            'prompt_bytes': size, 'within_budget': fits,
            'model_confirmed': ready, 'execution_ready': ready and fits and (not pending or fallback_accepted),
            'replacement_review': review, 'allowance_savings': None}


def workflow_usage(stages):
    """Sum explicitly attributed stage deltas; null means not measured.

    Caller must supply non-overlapping deltas. A stage not used is explicitly
    represented by zero counters, never silently assumed absent.
    """
    if not isinstance(stages, dict) or set(stages) != set(STAGES):
        raise ValueError('provide all seven stages, including explicit zero or unknown')
    totals = {}
    for metric in METRICS:
        values = [stages[s].get(metric) for s in STAGES]
        for v in values:
            if v is not None:
                integer(v, metric)
        totals[metric] = None if None in values else sum(values)
    for row in stages.values():
        for subset, whole in [('cached_input_tokens', 'input_tokens'), ('reasoning_output_tokens', 'output_tokens')]:
            if row.get(subset) is not None and row.get(whole) is not None and row[subset] > row[whole]:
                raise ValueError(f'{subset} exceeds {whole}')
    i, c, o = (totals[k] for k in ('input_tokens', 'cached_input_tokens', 'output_tokens'))
    for row in stages.values():
        if all(row.get(k) is not None for k in ('compaction_tokens', 'input_tokens', 'output_tokens')):
            if row['compaction_tokens'] > row['input_tokens'] + row['output_tokens']:
                raise ValueError('compaction_tokens exceeds gross stage usage')
    totals.update(gross_tokens=i+o if i is not None and o is not None else None,
                  uncached_input_tokens=i-c if i is not None and c is not None else None,
                  allowance_consumption=None)
    return totals


def allowance_delta(observation):
    """Only comparable, isolated provider window readings; percentage points."""
    if not isinstance(observation, dict) or observation.get('isolated') is not True:
        return None
    before, after = observation.get('before'), observation.get('after')
    if not isinstance(before, dict) or not isinstance(after, dict):
        return None
    keys = ('scope', 'limit_id', 'window', 'reset_at')
    if any(before.get(k) is None or before[k] != after.get(k) for k in keys):
        return None
    start, end = before.get('used_percent'), after.get('used_percent')
    if any(type(v) not in (int, float) or not 0 <= v <= 100 for v in (start, end)):
        return None
    if end < start:
        return None
    return {'percentage_points': round(end-start, 6), 'scope': before['scope'],
            'limit_id': before['limit_id'], 'window': before['window']}


def compare(req):
    baseline = workflow_usage(req['baseline'])
    candidate = workflow_usage(req['candidate'])
    b, c = baseline['gross_tokens'], candidate['gross_tokens']
    # Caller-supplied correctness and matched-condition assessment are required.
    valid = (req.get('comparable') is True and req.get('quality_preserved') is True
             and req.get('complete_accounting') is True and b is not None and c is not None and b > 0)
    ba = allowance_delta(req.get('baseline_allowance'))
    ca = allowance_delta(req.get('candidate_allowance'))
    allowance_comparable = valid and ba is not None and ca is not None and all(ba[k] == ca[k] for k in ('scope', 'limit_id', 'window')) and req.get('allowance_conditions_comparable') is True
    allowance_saving = round(ba['percentage_points'] - ca['percentage_points'], 6) if allowance_comparable else None
    return {'baseline': baseline, 'candidate': candidate, 'comparable_net_savings_percent': round(100*(b-c)/b, 3) if valid else None,
            'decision': ('beneficial' if c < b else 'not_beneficial') if valid else
                        ('quality_regression' if req.get('quality_preserved') is False else 'unknown'),
            'allowance_savings_percentage_points': allowance_saving, 'baseline_allowance': ba, 'candidate_allowance': ca,
            'evidence': 'caller-supplied stage deltas and comparability assessment'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('advise', 'compile', 'compare'))
    p.add_argument('file', type=Path, help='explicit JSON request file')
    a = p.parse_args()
    try:
        with a.file.open('rb') as stream:
            raw = stream.read(1048577)
        if len(raw) > 1048576:
            raise ValueError('request exceeds 1 MiB')
        data = json.loads(raw)
        result = {'advise': advise, 'compile': compile_prompt, 'compare': compare}[a.action](data)
        print(json.dumps(result, ensure_ascii=False, separators=(',', ':')))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
