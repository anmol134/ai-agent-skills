"""Run repeatable offline field checks with the full candidate checkout.

This is a real subprocess/filesystem/journal exercise, not a model benchmark.
All gateway metadata and model answers in the harness scenario are fixtures.
"""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

from harness import Harness
from prompt_intelligence import METRICS, STAGES

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'pilot'
SKILL = ROOT / 'skills/ai-resource-optimizer'
PYTHON = [sys.executable, '-B']
KEY = json.loads((PILOT / 'answer-key.json').read_text())
TASKS = json.loads((PILOT / 'tasks.json').read_text())
EXPECTED = {
    'm01': '43/60', 'm02': '2/3', 'm03': '1234567/7654321', 'm04': '367/880',
    'j01': '{"count":0,"id":"0042","active":false}', 'j02': '["007","12","012","7"]',
    'j03': '["D","B"]', 'j04': '{"amount":"12.00","approved":true,"note":null}',
    'e01': '{"date":"2026-10-04","reference":"00018"}', 'e02': '17',
    'e03': '["alpha","gamma"]', 'e04': '{"source_total":120,"verified_total":101}',
}
PLAN = [dict(task=t['task'], arm=a, run=r, model='fixture/local', expected_route='fixture/local',
             variant='fixture', cache_regime='off', environment='offline-field-fixture',
             runtime_advanced=False, quality_mode='raw')
        for r in (1, 2, 3) for t in TASKS for a in ('A', 'A+', 'B')]


def run(*args):
    result = subprocess.run([*PYTHON, *map(str, args)], capture_output=True,
                            text=True, encoding='utf-8', timeout=30)
    if result.returncode:
        raise RuntimeError(f"subprocess exited {result.returncode}: {result.stderr[-1000:]}")
    return result.stdout


def fixture(identity, _prompt):
    raw = EXPECTED[identity['task']]
    if identity['arm'] == 'A+':
        raw = 'Result: ' + raw
    if identity['arm'] == 'B' and identity['task'] == 'e02':
        raw = '99'
    stages = {s: {m: 0 for m in METRICS} for s in STAGES}
    stages[STAGES[0]].update(input_tokens=10, output_tokens=2, model_requests=1)
    attempt = dict(headers={'X-Routed-Via':'fixture/local','X-Fallback-Attempts':'0'},
                   http_status=200, cache_hit=False, measurement_basis='provider_reported',
                   usage=dict(prompt_tokens=10, completion_tokens=2))
    return dict(status='completed', raw_answer=raw, stages=stages, complete_accounting=True,
                measurement_basis='provider_reported',
                gateway=dict(cache_disabled_confirmed=True, compression_off_confirmed=True,
                             accounting_complete=True, attempts=[attempt]))


def field(work):
    checks = []

    def check(condition, name):
        if not condition:
            raise AssertionError(name)
        checks.append(name)

    catalog = work / 'test skill catalog'
    link = catalog / SKILL.name
    for _ in range(2):
        run(ROOT / 'scripts/install.py', '--skills-dir', catalog)
    check(link.samefile(SKILL) and (link / 'SKILL.md').is_file(), 'install and repeat install')
    for _ in range(2):
        run(ROOT / 'scripts/uninstall.py', '--skills-dir', catalog)
    check(not link.exists() and not link.is_symlink(), 'uninstall and repeat uninstall')

    project = work / 'Hindi test project परीक्षण'
    project.mkdir()
    notes = project / 'README.md'
    notes.write_text('# Project notes\n\nSanket: रिकॉर्ड 0042 approved.\n', encoding='utf-8')
    state = work / 'local state'
    cli = SKILL / 'scripts/aroce.py'

    def app(action, *args, location=state):
        return json.loads(run(cli, '--state', location, '-p', project, action, *args))

    check(app('submit', SKILL / 'examples/jobs.json')['submitted'] == 2, 'submit real CLI jobs')
    result = app('run')
    check([r['status'] for r in result] == ['done','deferred'], 'execute and preserve review gate')
    result2 = app('run')
    check(result2[0]['status'] == 'cached' and result2[0]['result'] == result[0]['result'], 'repeat cache')
    resumed = app('resume')
    hashes = result[0]['result']['outputs']
    blob = Path(resumed['artifact_directory']) / hashes['size.json']
    check(blob.is_file(), 'resume finds validated artifact')
    original = blob.read_bytes()
    blob.write_bytes(b'field simulation: corrupt disposable cache')
    check(app('run')[0]['status'] != 'cached', 'corrupt artifact not accepted as a cache hit')
    check(blob.read_bytes() == original, 'corrupt artifact rebuilt byte-for-byte')

    checkpoint = work / 'checkpoint.json'
    checkpoint.write_text(json.dumps({'objective':'Resume offline field check','constraints':['Keep records private']}))
    app('checkpoint', checkpoint)
    check(app('resume')['handoff']['objective'] == 'Resume offline field check', 'checkpoint persists across processes')
    app('index', 'README.md')
    check('0042' in json.dumps(app('read', 'README.md', 1, 3)), 'read indexed unicode notes')
    check('0042' in json.dumps(app('search','Sanket','README.md')), 'retrieve indexed evidence')
    backup = work / 'backup'
    app('backup', backup)
    check(app('resume', location=backup)['handoff']['objective'] == 'Resume offline field check', 'restore backup in fresh state')

    db = work / '108-trial journal.db'
    with Harness(db, KEY, PLAN, TASKS, max_trials=len(PLAN)) as h:
        check(len(h.run(fixture, limit=37)['records']) == 37, 'journal partial progress')
    callbacks = []
    def tracked(p, task):
        callbacks.append((p['task'], p['run'], p['arm']))
        return fixture(p, task)
    with Harness(db, KEY, PLAN, TASKS, max_trials=len(PLAN)) as h:
        report = h.run(tracked, limit=len(PLAN))
        check(len(callbacks) == 71 and len(set(callbacks)) == 71, 'resume 71 unexecuted trials without duplicates')
        check(h.step(tracked) is None and len(callbacks) == 71, 'finished journal never reruns a completed trial')
    tally = {x['arm']: x for x in report['evaluation']['clean_matched_descriptive']['groups']}
    check({a: r['raw_passes'] for a,r in tally.items()} == {'A':36,'A+':0,'B':33}, 'raw fixture tally')
    check(tally['A+']['raw_outcomes'] == {'format_error':36} and tally['B']['raw_outcomes']['wrong_value'] == 3,
          'format and content failures distinguished')
    for name, value in [('plan', PLAN), ('records', report['records'])]:
        (work / f'{name}.json').write_text(json.dumps(value), encoding='utf-8')
    files = (PILOT/'answer-key.json', work/'plan.json', work/'records.json')
    cli_report = json.loads(run(PILOT/'gated_score.py', *files))
    check(cli_report == report['evaluation'], 'public scoring CLI agrees with journal report')

    crashdb = work/'crash.db'
    abrupt = subprocess.run([*PYTHON, __file__, '--crash-fixture', str(crashdb)],
                            capture_output=True, timeout=30)
    check(abrupt.returncode == 73, 'actual executor process terminates after claim')
    with Harness(crashdb, KEY, PLAN, TASKS, max_trials=len(PLAN)) as h:
        check(h.report()['pending_indices'] == [0], 'interrupted claim remains visible')
        try:
            h.step(lambda *_: (_ for _ in ()).throw(AssertionError('interrupted callback reran')))
        except RuntimeError as error:
            check('unresolved' in str(error), 'interrupted claim blocks duplicate execution')
        else:
            raise AssertionError('interrupted trial was not blocked')
    return {'platform': platform.system(), 'python': platform.python_version(),
            'checks': checks, 'passed': len(checks), 'fixture_trials': len(PLAN),
            'fixture_correct_by_arm': {a: r['raw_passes'] for a,r in tally.items()},
            'live_model_calls': 0}


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--crash-fixture':
        with Harness(sys.argv[2], KEY, PLAN, TASKS, max_trials=len(PLAN)) as runner:
            runner.step(lambda *_: os._exit(73))
    elif len(sys.argv) == 1:
        with TemporaryDirectory(prefix='aroce-field-') as scratch:
            print(json.dumps(field(Path(scratch)), ensure_ascii=False, indent=2))
    else:
        raise SystemExit('usage: python -B pilot/field_test.py')
