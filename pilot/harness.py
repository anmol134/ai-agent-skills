"""Offline benchmark orchestration. Trusted host supplies a synchronous executor.
No network, shell execution, model selection or automatic retry in this module.
"""
import hashlib
import json
import os
import stat
import sqlite3
import time
from pathlib import Path
from gated_score import _prepare, evaluate
from boundary import admit_record, bound


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class Harness:
    def __init__(self, path, key, plan, tasks, *, max_trials):
        if type(max_trials) is not int or not isinstance(plan,list) or not 1 <= len(plan) <= max_trials <= 18000:
            raise ValueError('schedule exceeds explicit trial limit')
        bound(plan, max_bytes=8*1024*1024)
        bound(key, max_bytes=8*1024*1024)
        bound(tasks, max_bytes=8*1024*1024)
        if not isinstance(tasks, list) or len(tasks)>1000 or any(not isinstance(t, dict) or set(t) != {'task','prompt'} or not isinstance(t['task'],str) or not isinstance(t['prompt'],str) or not 1<=len(t['prompt'].encode())<=65536 for t in tasks):
            raise ValueError('invalid task prompts')
        self.tasks = {t['task']:t['prompt'] for t in tasks}
        if len(self.tasks)!=len(tasks) or any(p['task'] not in self.tasks for p in plan):
            raise ValueError('missing or duplicate task prompts')
        # Copy inputs, bind all scoring and execution inputs to the journal.
        self.key, self.plan = json.loads(canonical(key)), json.loads(canonical(plan))
        self._prepared = _prepare(self.key, self.plan)
        self.fingerprint = digest([self.key,self.plan,self.tasks,max_trials])
        path = Path(path)
        # Newly created journals are private before SQLite writes any records.
        # The caller must select a trusted parent directory.
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
        except FileExistsError:
            if not stat.S_ISREG(path.lstat().st_mode):
                raise ValueError('journal must be a regular file') from None
        self.db = sqlite3.connect(path, timeout=5, isolation_level=None)
        try:
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.execute('BEGIN IMMEDIATE')
            self.db.execute('CREATE TABLE IF NOT EXISTS manifest (id INTEGER PRIMARY KEY CHECK(id=1), digest TEXT NOT NULL)')
            self.db.execute('CREATE TABLE IF NOT EXISTS trials (idx INTEGER PRIMARY KEY, record TEXT)')
            row = self.db.execute('SELECT digest FROM manifest WHERE id=1').fetchone()
            if row is None:
                self.db.execute('INSERT INTO manifest VALUES (1,?)',(self.fingerprint,))
            elif row[0]!=self.fingerprint:
                raise ValueError('journal manifest mismatch')
            self.db.commit()
        except BaseException:
            self.db.rollback(); self.db.close(); raise

    def close(self):
        self.db.close()

    def __enter__(self): return self
    def __exit__(self,*args): self.close()

    def _failure(self,i,reason,status='failed'):
        return dict(self.plan[i],status=status,measurement_basis='unknown',complete_accounting=False,harness_error=reason)

    def step(self, execute):
        """Claim one trial durably before callback. Pending trials block progress.
        Callback gets only task prompt and planned identity, never answer key.
        It must enforce its own timeout, call budget, permissions and isolation.
        """
        if not callable(execute): raise ValueError('trusted executor required')
        self.db.execute('BEGIN IMMEDIATE')
        try:
            rows=self.db.execute('SELECT idx,record FROM trials ORDER BY idx').fetchall()
            if any(r is None for _,r in rows): raise RuntimeError('unresolved interrupted or active trial; do not retry')
            i=len(rows)
            if [j for j,_ in rows]!=list(range(i)) or i>len(self.plan): raise RuntimeError('invalid journal sequence')
            if i==len(self.plan): self.db.commit(); return None
            self.db.execute('INSERT INTO trials VALUES (?,NULL)',(i,)); self.db.commit()
        except BaseException:
            self.db.rollback(); raise
        start=time.monotonic()
        try:
            result=execute(json.loads(canonical(self.plan[i])),self.tasks[self.plan[i]['task']])
            record=dict(self.plan[i],**admit_record(result))
            if len(canonical(record).encode())>262144: raise ValueError('record too large')
            evaluate(self.key,self.plan,[record],_prepared=self._prepared)
        except TimeoutError:
            record=self._failure(i,'executor_timeout','timeout')
        except Exception:
            # Never persist exception text, which may contain credentials.
            record=self._failure(i,'executor_error_or_invalid_record')
        record['elapsed_ms']=round((time.monotonic()-start)*1000)
        self.db.execute('BEGIN IMMEDIATE')
        try:
            cur=self.db.execute('UPDATE trials SET record=? WHERE idx=? AND record IS NULL',(canonical(record),i))
            if cur.rowcount!=1: raise RuntimeError('trial no longer pending')
            self.db.commit()
        except BaseException:
            self.db.rollback(); raise
        return record

    def run(self,execute,*,limit):
        if type(limit) is not int or not 1<=limit<=len(self.plan): raise ValueError('explicit bounded step limit required')
        for _ in range(limit):
            if self.step(execute) is None: break
        return self.report()

    def report(self):
        rows=self.db.execute('SELECT idx,record FROM trials ORDER BY idx').fetchall()
        records=[json.loads(r) if r is not None else self._failure(i,'unresolved_interruption') for i,r in rows]
        return {'manifest_sha256':self.fingerprint,'pending_indices':[i for i,r in rows if r is None], 'records':records,'evaluation':evaluate(self.key,self.plan,records,_prepared=self._prepared)}
