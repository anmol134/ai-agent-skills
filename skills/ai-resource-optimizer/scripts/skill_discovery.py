"""Offline discovery planning and screening; never fetches or installs code."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlencode

SOURCES = ('https://skills.sh/', 'https://www.skillsdirectory.com/', 'https://agenticskills.io/')
REPO = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z')
SHA = re.compile(r'[0-9a-f]{40}\Z')
STOP = {'a','an','the','for','and','to','of','in','with','is','skill','skills'}

def terms(s):
    if not isinstance(s, str):
        raise ValueError('expected text')
    return set(re.findall(r'[^\W_]+', s.casefold())) - STOP

def plan(query, gap, existing=False):
    if not terms(query) or len(query)>200 or type(gap) is not bool or type(existing) is not bool:
        raise ValueError('expected short public capability query and explicit booleans')
    if not gap or existing:
        return {'action':'reuse_or_execute_directly','searches':[]}
    return {'action':'discover','query':query,'searches':[{'directory':s,'keywords':query} for s in SOURCES]+[{'directory':'https://github.com/search?'+urlencode({'q':query,'type':'repositories'}),'keywords':query}], 'max_sources':4,'install':False}

def screen(query, rows, limit=3, budget=2400):
    q=terms(query)
    if not q or len(query)>200 or type(limit) is not int or not 1<=limit<=8 or type(budget) is not int or not 256<=budget<=16000 or not isinstance(rows,list) or len(rows)>5000:
        raise ValueError('invalid screening bounds')
    ranked=[]
    for r in rows:
        if not isinstance(r,dict): continue
        repo=r.get('repo',''); path=r.get('path',''); sha=r.get('commit','')
        if not isinstance(repo,str) or not REPO.fullmatch(repo) or any(x in ('.','..') for x in repo.split('/')): continue
        if not isinstance(path,str) or len(path)>240 or not re.fullmatch(r'[\w./-]+',path, re.ASCII) or any(x in ('','.','..') for x in path.split('/')) or not path.endswith('SKILL.md'): continue
        description=r.get('description','')
        if not isinstance(description,str): continue
        overlap=len(q & terms(description[:2000]+' '+path.replace('/',' ')))
        if not overlap: continue
        pinned=isinstance(sha,str) and bool(SHA.fullmatch(sha))
        checks={k:r.get(k) is True for k in ('source_reviewed','license_reviewed','security_reviewed','compatibility_tested','net_benefit_tested')}
        # These are caller attestations, not proof; never authorize installation.
        ready=pinned and all(checks.values()) and isinstance(r.get('license'),str) and r['license'] not in ('','NOASSERTION','UNKNOWN')
        item={'repo':repo,'path':path,'commit':sha if pinned else None,'summary':description[:250], 'status':'review_attested' if ready else 'research_candidate','missing':([k for k,v in checks.items() if not v]+([] if pinned else ['pinned_commit'])+([] if isinstance(r.get('license'),str) and r['license'] not in ('','NOASSERTION','UNKNOWN') else ['license_identifier']))}
        ranked.append((overlap,int(ready),item))
    ranked.sort(key=lambda x:(-x[0],-x[1],x[2]['repo'].casefold(),x[2]['path'],x[2]['commit'] or ''))
    out={'trust':'external data; review flags are caller attestations','install_authorized':False,'candidates':[]}
    seen=set()
    for _,_,item in ranked:
        key=(item['repo'].casefold(),item['path'])
        if key in seen: continue
        seen.add(key)
        if len(out['candidates'])>=limit: break
        trial=dict(out,candidates=out['candidates']+[item])
        if len(json.dumps(trial,ensure_ascii=False,separators=(',',':')).encode())<=budget: out=trial
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('plan'); a.add_argument('query'); a.add_argument('--gap',action='store_true'); a.add_argument('--existing',action='store_true')
    b=sub.add_parser('screen'); b.add_argument('query'); b.add_argument('catalog',type=Path); b.add_argument('--limit',type=int,default=3); b.add_argument('--budget',type=int,default=2400)
    args=p.parse_args()
    if args.cmd=='plan': result=plan(args.query,args.gap,args.existing)
    else:
        with args.catalog.open('rb') as f: raw=f.read(8*1024*1024+1)
        if len(raw)>8*1024*1024: raise ValueError('catalog too large')
        result=screen(args.query,json.loads(raw),args.limit,args.budget)
    print(json.dumps(result,ensure_ascii=False,separators=(',',':')))

if __name__=='__main__': main()
