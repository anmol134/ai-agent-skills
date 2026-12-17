"""Score explicit pilot records locally. No inference, no network; no efficacy claims."""
import argparse
import json
from boundary import read_json
from pathlib import Path
from collections import Counter, defaultdict
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/ai-resource-optimizer/scripts'))
from amplification import verify
from quality import raw_verdict, validate_key
from prompt_intelligence import workflow_usage

ARMS = ('A','A+','B','C','C+','D')


def score(key, rows, *, _key_validated=False):
    if not isinstance(key,dict) or not key or len(key)>1000 or not isinstance(rows,list) or len(rows)>18000:
        raise ValueError('invalid pilot inputs')
    if not _key_validated:
        for checks in key.values(): validate_key(checks)
    groups=defaultdict(list); seen=set()
    for row in rows:
        task=row['task']; arm=row['arm']; model=row['model']; run=row['run']; env=row['environment']; cache=row['cache_regime']; variant=row['variant']
        if task not in key or arm not in ARMS or any(not isinstance(s,str) or not s.strip() for s in (model,env,cache,variant)) or type(run) is not int or not 1<=run<=20:
            raise ValueError('invalid trial identity')
        identity=(arm,model,env,cache,variant,task,run)
        if identity in seen: raise ValueError('duplicate trial')
        seen.add(identity)
        status=row['status']
        if status not in ('completed','failed','timeout','abstained'): raise ValueError('invalid status')
        if type(row['runtime_advanced']) is not bool: raise ValueError('runtime_advanced must be explicit')
        has_raw = 'raw_answer' in row
        if status != 'completed':
            quality = status
        elif has_raw:
            quality = raw_verdict(row['raw_answer'], key[task], _validated=True)
        else:
            quality = 'pass' if verify(row['answer'], key[task])['status'] == 'pass' else 'legacy_not_passed'
        passed = quality == 'pass'
        measured=(row.get('measurement_basis')=='provider_reported' and row.get('complete_accounting') is True and isinstance(row.get('stages'),dict))
        usage=workflow_usage(row['stages']) if measured else None
        gross=usage['gross_tokens'] if usage else None
        groups[(arm,model,env,cache,variant,row['runtime_advanced'])].append((passed,gross,task,run,has_raw,quality))
    results=[]
    for identity, vals in sorted(groups.items()):
        arm, model, env, cache, variant, assisted=identity
        n=len(vals); passes=sum(v[0] for v in vals); complete=all(v[1] is not None for v in vals)
        total=sum(v[1] for v in vals) if complete else None
        results.append(dict(arm=arm,model=model,environment=env,cache_regime=cache,variant=variant,runtime_advanced=assisted,trials=n,passes=passes,pass_rate=passes/n,
                            gross_tokens=total,gross_per_success=total/passes if total is not None and passes else None,
                            covered_items=len(set(v[2] for v in vals)),trial_ids=sorted([list(v[2:4]) for v in vals]),allowance_savings=None,
                            raw_trials=sum(v[4] for v in vals),
                            raw_response_trials=sum(v[4] for v in vals),
                            raw_passes=sum(v[0] and v[4] for v in vals),
                            raw_outcomes=dict(sorted(Counter(v[5] for v in vals if v[4]).items())),
                            legacy_trials=sum(not v[4] for v in vals),
                            legacy_passes=sum(v[0] and not v[4] for v in vals)))
    return {'groups':results,'status':'descriptive_pilot_only','note':'Public smoke tasks, not sealed held-out efficacy evidence. Caller-supplied usage, no independent authentication. Failed attempts count; missing measurements remain null. Do not compare unmatched trials or mix legacy and raw-output scores.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('key',type=Path);p.add_argument('records',type=Path);a=p.parse_args()
    try: print(json.dumps(score(read_json(a.key),read_json(a.records)),indent=2,ensure_ascii=False,allow_nan=False))
    except (ValueError,TypeError,KeyError,OSError,AttributeError) as e:p.exit(2,f'invalid pilot: {e}\n')
if __name__=='__main__':main()
