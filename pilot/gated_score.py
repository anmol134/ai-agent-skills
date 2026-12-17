"""Fail-closed offline gateway pilot scoring. No inference or network."""
import argparse
import json
from boundary import read_json
from pathlib import Path
from score import score
from gateway_guard import inspect_trial
from prompt_intelligence import workflow_usage


def identity(row):
    return tuple(row[k] for k in ('task','run','arm','model','variant','environment','cache_regime','runtime_advanced'))


def _prepare(key, plan):
    """A predeclared A/A+/B schedule; all arms retained, no cherry-picking.

    The plan must be stored independently before executing the pilot. This code
    does not authenticate that provenance, model identity, or usage reports.
    """
    if not isinstance(plan,list) or not 1<=len(plan)<=18000:
        raise ValueError('invalid plan')
    score(key, [])
    # Existing scorer validates the identity and the answer key.
    schedule={}; blocks={}; quality_modes={}
    for p in plan:
        if type(p) is not dict or set(p)-{'task','run','arm','model','variant','environment',
                                          'cache_regime','runtime_advanced','expected_route','quality_mode'}:
            raise ValueError('invalid planned identity fields')
        i=identity(p)
        score(key,[dict(p,status='abstained',measurement_basis='unknown')], _key_validated=True)
        if p['arm'] not in ('A','A+','B') or p['runtime_advanced'] is not False:
            raise ValueError('pure student A/A+/B plan required')
        if i in schedule: raise ValueError('duplicate planned trial')
        route=p['expected_route']
        if route!=p['model']: raise ValueError('model must be exact provider/model route')
        # Validate route using the same guard as observations.
        inspect_trial(route,[{'http_status':200}])
        schedule[i]=p
        b=i[:2]+i[3:]
        mode = p.get('quality_mode', 'compat')
        if mode not in ('compat', 'raw'):
            raise ValueError('invalid planned quality mode')
        if b in quality_modes and quality_modes[b] != mode:
            raise ValueError('block quality mode must match across arms')
        quality_modes[b] = mode
        blocks.setdefault(b,set()).add(p['arm'])
    if any(a!={'A','A+','B'} for a in blocks.values()):
        raise ValueError('each block requires all three arms')
    return schedule, blocks


def evaluate(key, plan, rows, *, _prepared=None):
    if not isinstance(rows,list) or len(rows)>18000:
        raise ValueError('invalid observations')
    schedule, blocks = _prepare(key, plan) if _prepared is None else _prepared
    validated=[]; missing_raw=[]
    for row in rows:
        i = identity(row)
        if i not in schedule:
            raise ValueError('unplanned trial')
        if schedule[i].get('quality_mode') == 'raw':
            if row.get('status') == 'completed' and not isinstance(row.get('raw_answer'), str):
                missing_raw.append(list(i))
            # Route all planned raw trials through the same scorer. A missing
            # completed capture is invalid output, never a legacy fallback.
            row = dict(row, raw_answer=row.get('raw_answer'))
        validated.append(row)
    descriptive=score(key,validated,_key_validated=True)
    audited={}; audit=[]
    for r in validated:
        i=identity(r)
        if i not in schedule: raise ValueError('unplanned trial')
        if i in audited: raise ValueError('duplicate observation')
        g=r.get('gateway')
        if not isinstance(g,dict):
            verdict={'status':'unverified','issues':[],'unknowns':['gateway_evidence_missing'],'gross_tokens':None}
        else:
            try:
                verdict=inspect_trial(schedule[i]['expected_route'],g.get('attempts'),cache_disabled_confirmed=g.get('cache_disabled_confirmed'),compression_off_confirmed=g.get('compression_off_confirmed'),accounting_complete=g.get('accounting_complete'))
            except (ValueError,TypeError,KeyError):
                verdict={'status':'unverified','issues':[],'unknowns':['invalid_gateway_evidence'],'gross_tokens':None}
        unknown=set(verdict['unknowns'])
        # A successful output cannot be attributed to a zero-call workflow.
        # All workflow stages must reconcile to the recorded gateway attempts.
        usage=None
        if r.get('measurement_basis')=='provider_reported' and r.get('complete_accounting') is True and isinstance(r.get('stages'),dict):
            usage=workflow_usage(r['stages'])
        if verdict['gross_tokens'] is None or usage is None or usage['gross_tokens'] is None:
            unknown.add('usage_unverified')
        elif usage['gross_tokens']!=verdict['gross_tokens'] or usage['model_requests']!=verdict.get('calls'):
            unknown.add('stage_gateway_accounting_mismatch')
        if verdict['status']=='eligible_for_matched_comparison' and unknown:
            verdict['status']='unverified'
        verdict['unknowns']=sorted(unknown)
        verdict['trial']=list(i)
        audit.append(verdict); audited[i]=(r,verdict)
    missing=[list(i) for i in schedule if i not in audited]
    clean=[]; excluded=[]; mixed_quality_blocks=[]
    missing_raw_ids = {tuple(i) for i in missing_raw}
    for b in blocks:
        ids=[b[:2]+(a,)+b[2:] for a in ('A','A+','B')]
        if all(i not in missing_raw_ids and i in audited and audited[i][1]['status']=='eligible_for_matched_comparison' for i in ids):
            completed_modes = {'raw_answer' in audited[i][0] for i in ids
                               if audited[i][0]['status'] == 'completed'}
            if len(completed_modes) > 1:
                mixed_quality_blocks.append(list(b))
                excluded.append(list(b))
            else:
                clean.extend(audited[i][0] for i in ids)
        else: excluded.append(list(b))
    ready=not missing and not excluded
    return {'status':'clean_schedule_complete' if ready else 'schedule_not_clean',
            'planned_trials':len(schedule),'observed_trials':len(rows),'missing_trials':missing,
            'excluded_blocks':excluded,'mixed_quality_blocks':mixed_quality_blocks,'missing_raw_outputs':missing_raw,'audit':audit,'all_observed_descriptive':descriptive,
            'clean_matched_descriptive':score(key,clean,_key_validated=True) if clean else None,
            'release_efficacy_established':False,'allowance_savings':None,
            'note':'Clean subset is diagnostic only; incomplete/contaminated schedules cannot support efficacy claims. Caller evidence not authenticated.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for x in ('key','plan','records'): p.add_argument(x,type=Path)
    a=p.parse_args()
    try: print(json.dumps(evaluate(read_json(a.key),read_json(a.plan),read_json(a.records)),indent=2,allow_nan=False))
    except (ValueError,TypeError,KeyError,OSError,AttributeError) as e:p.exit(2,f'invalid pilot: {e}\n')
if __name__=='__main__':main()
