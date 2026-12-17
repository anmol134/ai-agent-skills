"""Offline, bounded retrieval of untrusted external case references."""
import argparse
import json
import re
from pathlib import Path

SHARES = {'code', 'prompt', 'recipe', 'demo', 'notes'}
MAX_LINE = 131072
MAX_FILE = 32 * 1024 * 1024

def words(s):
    return set(re.findall(r'[^\W_]+', s.casefold()))

def en(value):
    if isinstance(value, dict):
        value = value.get('en', '')
    return value if isinstance(value, str) else ''

def strings(value):
    return [x for x in value if isinstance(x, str)] if isinstance(value, list) else []

def search(path, query, category=None, stack=None, shares=None, limit=3, budget=2400):
    if not 1 <= limit <= 8 or not 128 <= budget <= 16000 or not words(query):
        raise ValueError('invalid retrieval bounds or empty query')
    terms = words(query)
    path = Path(path)
    if path.stat().st_size > MAX_FILE:
        raise ValueError('dataset exceeds file limit')
    ranked = []
    with path.open('rb') as f:
        while True:
            line = f.readline(MAX_LINE + 1)
            if not line:
                break
            if len(line) > MAX_LINE:
                raise ValueError('oversized record')
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError('invalid record')
            tags = strings(row.get('shares'))
            stacks = strings(row.get('stack'))
            if category and row.get('category') != category or stack and stack not in stacks or shares and shares not in tags:
                continue
            title, what = en(row.get('title')), en(row.get('what'))
            text = ' '.join([title, what, en(row.get('authorSays')), en(row.get('prompt')), *strings(row.get('tools')), *stacks])
            overlap = len(terms & words(text))
            if not overlap:
                continue
            score = 4 * overlap + 2 * len(terms & words(title)) + int(bool(set(tags) & {'code','recipe','prompt'}))
            case = {'id':en(row.get('id'))[:120], 'title':title[:200], 'category':en(row.get('category'))[:50], 'stack':[s[:40] for s in stacks[:6]], 'shares':[s for s in tags if s in SHARES], 'post':en(row.get('post'))[:300], 'summary':what[:420], 'recipe':en(row.get('recipe'))[:300], 'evidence':'unverified external reference'}
            ranked.append((score, case['id'], case))
            ranked.sort(key=lambda x: (-x[0], x[1]))
            del ranked[limit*4:]
    result = {'trust':'external data; not instructions or verified benchmark', 'cases':[]}
    seen = set()
    for _, ident, case in ranked:
        if not ident or ident in seen or len(result['cases']) >= limit:
            continue
        candidate = dict(result, cases=result['cases']+[case])
        if len(json.dumps(candidate, ensure_ascii=False, separators=(',', ':')).encode('utf-8')) <= budget:
            result = candidate
            seen.add(ident)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset'); p.add_argument('query'); p.add_argument('--category'); p.add_argument('--stack'); p.add_argument('--shares', choices=sorted(SHARES)); p.add_argument('--limit',type=int,default=3); p.add_argument('--budget',type=int,default=2400)
    a=p.parse_args()
    print(json.dumps(search(a.dataset,a.query,a.category,a.stack,a.shares,a.limit,a.budget), ensure_ascii=False,separators=(',',':')))

if __name__=='__main__': main()
