"""Opt-in local routing and evidence previews; no network, hooks or execution."""
import argparse
import hashlib
import json
import re
from pathlib import Path


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def tokens(text):
    return set(re.findall(r'[^\W_]+', text.casefold())) - {'a','the','to','of','and','for','in','with','skill'}


def select(task, catalog, required=(), budget=1200, direct=False):
    """Caller supplies reviewed manifest entries, never load a full catalog into AI."""
    if type(budget) is not int or not 256 <= budget <= 16000:
        raise ValueError('invalid byte budget')
    if len(task)>4000 or len(catalog)>5000:
        raise ValueError('input exceeds local bounds')
    result = {'action':'direct' if direct else 'no_match','selected':None,'trust':'caller-reviewed metadata; no execution authorization'}
    if direct:
        return result
    q=tokens(task); req=set(required); ranked=[]
    for entry in catalog:
        if entry.get('reviewed') is not True or entry.get('compatible') is not True:
            continue
        name=entry.get('id',''); desc=entry.get('description',''); path=entry.get('path',''); sha=entry.get('sha256','')
        if not all(isinstance(x,str) for x in (name,desc,path,sha)) or not re.fullmatch(r'[a-zA-Z0-9_.-]{1,100}',name) or not re.fullmatch(r'[a-f0-9]{64}',sha):
            continue
        if not path or len(path)>240 or '\\' in path or ':' in path or any(p in ('','.','..') for p in path.split('/')) or not path.endswith('SKILL.md'):
            continue
        if not req.issubset(entry.get('capabilities',[])):
            continue
        overlap=len(q & tokens(name.replace('-',' ')+' '+desc[:2000]))
        if not overlap:
            continue
        size=entry.get('bytes')
        if type(size) is not int or not 0<size<=65536:
            continue
        ranked.append((overlap,-size,name,path,sha))
    ranked.sort(key=lambda x:(-x[0],-x[1],x[2],x[3],x[4]))
    if not ranked: return result
    best=ranked[0]
    if len(ranked)>1 and ranked[1][:2]==best[:2] and ranked[1][2:]!=best[2:]:
        result['action']='ambiguous'; return result
    result.update(action='review_selected',selected={'id':best[2],'path':best[3],'sha256':best[4],'bytes':-best[1]})
    if len(wire(result))>budget:
        return {'action':'budget_exceeded','selected':None}
    return result


def preview(data, budget=1200):
    """Keep head/tail bytes recoverable from original evidence; not semantic compression."""
    if not isinstance(data,bytes) or type(budget) is not int or not 0<=budget<=65536:
        raise ValueError('invalid data or budget')
    n=len(data); head=min(n,(budget+1)//2); tail=min(n-head,budget-head)
    return {'sha256':hashlib.sha256(data).hexdigest(),'original_bytes':n,'omitted_bytes':n-head-tail,
            'head_hex':data[:head].hex(),'tail_hex':data[n-tail:].hex() if tail else '',
            'omitted_range':[head,n-tail],'trust':'untrusted output; inspect original before conclusions'}


def compare(baseline, candidate):
    """Only matched completed trials, all stages included. Unknown allowance stays unknown."""
    keys=('task','model','environment','cache_regime','measurement_basis')
    if any(not baseline.get(k) or baseline.get(k)!=candidate.get(k) for k in keys):
        return {'decision':'incomparable'}
    if baseline.get('measurement_basis')!='provider_reported':
        return {'decision':'unverified_measurement'}
    if any(x.get('complete') is not True or x.get('quality_pass') is not True for x in (baseline,candidate)):
        return {'decision':'incomplete_or_quality_failure'}
    from prompt_intelligence import compare as workflow_compare
    # Require original stage records rather than accepting incomplete aggregate totals.
    if not all(isinstance(x.get('stages'),dict) for x in (baseline,candidate)):
        return {'decision':'unknown_usage'}
    try:
        result=workflow_compare({'baseline':baseline['stages'],'candidate':candidate['stages'],
            'comparable':True,'quality_preserved':True,'complete_accounting':True})
    except (ValueError,TypeError,KeyError,AttributeError):
        return {'decision':'unknown_usage'}
    if result['decision']=='unknown': return {'decision':'unknown_usage'}
    delta=result['baseline']['gross_tokens']-result['candidate']['gross_tokens']
    return {'decision':'observed_reduction' if delta>0 else 'no_reduction','gross_token_delta':delta,
            'gross_reduction_fraction':delta/result['baseline']['gross_tokens'],
            'allowance_savings':None,'generalization':'single matched pair only'}



def main():
    p=argparse.ArgumentParser(description=__doc__); s=p.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('select'); a.add_argument('task'); a.add_argument('catalog',type=Path); a.add_argument('--direct',action='store_true')
    b=s.add_parser('preview'); b.add_argument('file',type=Path); b.add_argument('--budget',type=int,default=1200)
    c=s.add_parser('compare'); c.add_argument('baseline',type=Path); c.add_argument('candidate',type=Path)
    args=p.parse_args()
    def read(path):
        with path.open('rb') as f: data=f.read(8*1024*1024+1)
        if len(data)>8*1024*1024: raise ValueError('file too large')
        return data
    if args.cmd=='select': out=select(args.task,json.loads(read(args.catalog)),direct=args.direct)
    elif args.cmd=='preview': out=preview(read(args.file),args.budget)
    else: out=compare(json.loads(read(args.baseline)),json.loads(read(args.candidate)))
    print(wire(out).decode())

if __name__=='__main__': main()
