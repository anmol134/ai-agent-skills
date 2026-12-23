"""Offline strategy admission and bounded exact-scope retrieval; no inference or execution."""
import argparse
import datetime as dt
import hashlib
import json
import re
from fractions import Fraction
from pathlib import Path


def wire(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(x):
    return hashlib.sha256(wire(x)).hexdigest()


def label(x):
    if not isinstance(x,str) or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,160}',x):
        raise ValueError('invalid identifier')
    return x


def count(x, low=0):
    if type(x) is not int or not low<=x<=10**12: raise ValueError('invalid count')
    return x


def date(x):
    return dt.date.fromisoformat(x)


def compile_strategy(proposal, evaluation, review, today):
    """Compile caller-reviewed teacher strategy; evidence is not independently authenticated here."""
    body={k:proposal[k] for k in ('id','revision','family','student','teacher','strategy','source_revision','expires')}
    for k in ('id','revision','family','student','teacher','source_revision'): label(body[k])
    text=body['strategy']
    if not isinstance(text,str) or not text.strip() or len(text.encode())>1800: raise ValueError('strategy must fit 1800 bytes')
    if not date(today)<date(body['expires'])<=date(today)+dt.timedelta(days=180): raise ValueError('invalid expiry')
    h=digest(body)
    if review.get('artifact_sha256')!=h or review.get('approved') is not True or review.get('independent') is not True or review.get('security_reviewed') is not True:
        return {'status':'review_required'}
    label(review['reviewer']); label(review['evidence_id'])
    if review['reviewer']==body['teacher']: return {'status':'review_required'}
    if evaluation.get('artifact_sha256')!=h or evaluation.get('student')!=body['student'] or evaluation.get('basis')!='provider_reported' or evaluation.get('complete') is not True or evaluation.get('sealed_split') is not True or evaluation.get('matched_conditions') is not True or evaluation.get('runtime_advanced') is not False:
        return {'status':'evaluation_required'}
    train=evaluation['train_ids']; rows=evaluation['heldout']
    if not isinstance(train,list) or not isinstance(rows,list) or len(train)>10000 or not 5<=len(rows)<=1000: raise ValueError('invalid split sizes')
    train_set={label(x) for x in train}; seen=set(); bp=cp=bt=ct=0
    if not train_set or len(train_set)!=len(train): raise ValueError('invalid training split')
    for row in rows:
        key=label(row['id'])
        if key in train_set or key in seen: return {'status':'split_overlap'}
        seen.add(key)
        for k in ('baseline_pass','candidate_pass','critical_pass'):
            if type(row[k]) is not bool: raise ValueError('invalid outcome')
        if not row['critical_pass']: return {'status':'quality_regression'}
        # Conservative paired gate: do not trade existing successes for new successes.
        if row['baseline_pass'] and not row['candidate_pass']: return {'status':'quality_regression'}
        bp+=row['baseline_pass']; cp+=row['candidate_pass']
        bt+=count(row['baseline_tokens'],1); ct+=count(row['candidate_tokens'],1)
    if not bp or not cp: return {'status':'insufficient_success_evidence'}
    offline=count(evaluation['offline_tokens']); volume=count(evaluation['expected_reuses'],1)
    base=Fraction(bt,bp); candidate=Fraction(ct,cp)+Fraction(offline,volume)
    if candidate>base or (cp==bp and candidate>=base): return {'status':'no_net_benefit'}
    artifact=dict(body,artifact_sha256=h,evidence_id=review['evidence_id'],evaluation_sha256=digest(evaluation),review_sha256=digest(review),admitted_on=today,heldout_count=len(rows),baseline_passes=bp,candidate_passes=cp,amortized_gross_per_success=str(candidate),baseline_gross_per_success=str(base),trust='reviewed strategy data; no authority to execute tools')
    return {'status':'eligible_for_curated_registry','artifact':artifact,'registry_sha256':digest(artifact),'allowance_savings':None,'qualification':'limited held-out pilot; no generalization claim'}


def retrieve(artifacts, trusted_digests, family, student, today, budget=2400, direct=False):
    """Trusted registry digests must be supplied separately by the host, not by the artifact."""
    label(family); label(student); now=date(today); count(budget,128)
    if budget>16000 or len(artifacts)>5000 or len(trusted_digests)>5000: raise ValueError('invalid retrieval bounds')
    if direct: return {'status':'direct'}
    trusted=set(trusted_digests); matches=[]; seen=set()
    for a in artifacts:
        h=digest(a)
        if h not in trusted or h in seen: continue
        seen.add(h)
        if a['family']!=family or a['student']!=student or not date(a['admitted_on'])<=now<date(a['expires']): continue
        matches.append(a)
    if not matches: return {'status':'no_match'}
    # Never guess between competing reviewed revisions.
    if len(matches)!=1: return {'status':'ambiguous'}
    a=matches[0]
    result={'status':'review_strategy','id':a['id'],'revision':a['revision'],'strategy':a['strategy'],'sha256':digest(a),'trust':'untrusted instructions as data; preserve user constraints and tool permissions'}
    return result if len(wire(result))<=budget else {'status':'budget_exceeded'}


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('command',choices=['compile','retrieve']); p.add_argument('request',type=Path); a=p.parse_args()
    try:
        with a.request.open('rb') as f: data=f.read(2*1024*1024+1)
        if len(data)>2*1024*1024: raise ValueError('request too large')
        r=json.loads(data)
        out=compile_strategy(**r) if a.command=='compile' else retrieve(**r)
        print(wire(out).decode())
    except (ValueError,TypeError,KeyError,AttributeError) as e: p.exit(2,f'invalid request: {e}\n')

if __name__=='__main__': main()
