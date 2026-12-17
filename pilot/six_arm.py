"""Provider-independent randomized benchmark design; public fixtures only here."""
import hashlib
import json
import random
import re

ARMS=('A','A+','B','C','C+','D')
DETERMINATION={'objective','human','model_judgment'}
DIGEST=re.compile(r'[0-9a-f]{64}',re.ASCII)
ITEM=re.compile(r'[A-Za-z0-9_.-]{1,80}',re.ASCII)
STATUSES={'completed','failed','timeout','abstained','interrupted','contaminated'}
METRICS=('gross_input_tokens','uncached_input_tokens','output_tokens','reasoning_tokens',
         'tool_calls','retries','elapsed_ms','cost_microunits','user_interventions',
         'runner_cpu_ms','runner_peak_bytes','allowance_units')


def _wire(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def commitment(obj):
    return hashlib.sha256(_wire(obj)).hexdigest()


def design(items, *, training_digests, repeats, seed, basic, advanced):
    """Result has IDs and commitments, never prompts or answer key.

    Host keeps the held-out set private. Hash disjointness is not proof of
    semantic disjointness. Freeze the returned manifest before inference.
    """
    if (type(repeats) is not int or not 3<=repeats<=20 or type(seed) is not int
        or not 0<=seed<2**64 or type(items) is not list or not 1<=len(items)<=128):
        raise ValueError('invalid benchmark bounds')
    if any(type(s) is not str or not 1<=len(s)<=250 for s in (basic,advanced)) or basic==advanced:
        raise ValueError('distinct pinned model revisions required')
    if type(training_digests) is not list or len(training_digests)>10000 or any(
        type(h) is not str or not DIGEST.fullmatch(h) for h in training_digests):
        raise ValueError('invalid training commitments')
    hashes=set(training_digests)
    seen=set()
    for item in items:
        if (type(item) is not dict or set(item)!={'id','sha256','scoring'}
            or type(item['id']) is not str or not ITEM.fullmatch(item['id'])
            or type(item['sha256']) is not str or not DIGEST.fullmatch(item['sha256'])
            or item['scoring'] not in DETERMINATION or item['id'] in seen or item['sha256'] in hashes):
            raise ValueError('invalid or overlapping benchmark item')
        seen.add(item['id']); hashes.add(item['sha256'])
    items=sorted(items,key=lambda v:v['id'])
    rng=random.Random(seed)
    blocks=[(i,r) for i in items for r in range(1,repeats+1)]
    rng.shuffle(blocks)
    trials=[]
    for item, repeat in blocks:
        arms=list(ARMS)
        rng.shuffle(arms)
        for arm in arms:
            trials.append({'task':item['id'],'repeat':repeat,'arm':arm,
                'model':basic if arm in ARMS[:3] else advanced,'scoring':item['scoring']})
    manifest={'version':1,'seed':seed,'repeats':repeats,'items':items,
              'training_commitment':commitment(sorted(training_digests)),'trials':trials}
    return {'manifest':manifest,'sha256':commitment(manifest)}


def summarize(frozen, observations):
    manifest=frozen['manifest']
    if commitment(manifest)!=frozen['sha256']:
        raise ValueError('manifest hash mismatch')
    def key(row):
        return row['task'],row['repeat'],row['arm']
    planned={key(row):row for row in manifest['trials']}
    seen={}
    if type(observations) is not list or len(observations)>len(planned):
        raise ValueError('invalid observation count')
    for row in observations:
        k=key(row)
        if k not in planned or k in seen or row.get('model')!=planned[k]['model']:
            raise ValueError('unmatched or duplicate observation')
        status=row.get('status')
        assisted=row.get('runtime_advanced_assistance')
        if status not in STATUSES or type(assisted) is not bool or row.get('scoring')!=planned[k]['scoring']:
            raise ValueError('missing explicit observation evidence')
        if status=='completed' and any(type(row.get(f)) is not bool for f in ('quality_pass','critical_pass')):
            raise ValueError('unscored completed observation')
        for metric in METRICS:
            v=row.get(metric)
            if v is not None and (type(v) is not int or not 0<=v<=10**15):
                raise ValueError('invalid metric')
        seen[k]=row
    failed_status={}
    for row in seen.values():
        s=row['status']
        failed_status[s]=failed_status.get(s,0)+1
    missing=sorted(set(planned)-set(seen))
    paired={}
    for kind in sorted(DETERMINATION):
        blocks={(trial['task'],trial['repeat']) for trial in planned.values() if trial['scoring']==kind}
        clean=[]
        for task,repeat in sorted(blocks):
            rows=[seen.get((task,repeat,arm)) for arm in ARMS]
            if all(r is not None and not r['runtime_advanced_assistance'] and r['status']!='contaminated'
                   for r in rows):
                clean.append(rows)
        diagnostics={}
        for idx,arm in enumerate(ARMS):
            rows=[b[idx] for b in clean]
            wins=sum(r['status']=='completed' and r['quality_pass'] and r['critical_pass'] for r in rows)
            metrics={m:sum(r[m] for r in rows) if rows and all(r.get(m) is not None for r in rows) else None
                     for m in METRICS}
            cost=metrics['cost_microunits']
            diagnostics[arm]={'passes':wins,'blocks':len(rows),'metrics':metrics,
                              'cost_per_success_microunits':cost/wins if cost is not None and wins else None}
        a,b,c=(diagnostics[arm]['passes'] for arm in ('A','B','C'))
        paired[kind]={'arms':diagnostics,'excluded_blocks':len(blocks)-len(clean),
                      'descriptive_gap_closure':(b-a)/(c-a) if c>a else None}
    return {'planned':len(planned),'observed':len(seen),'missing':missing,'statuses':failed_status,
            'assisted_trials':sum(r['runtime_advanced_assistance'] for r in seen.values()),
            'paired_diagnostics':paired,'release_efficacy_established':False,
            'record_ledger':[{'trial':list(k),'status':r['status'],
                              'runtime_advanced_assistance':r['runtime_advanced_assistance']}
                             for k,r in sorted(seen.items())]}
