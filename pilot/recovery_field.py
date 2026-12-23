"""Exercise recovery on real, disposable local files, no model or network."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/ai-resource-optimizer/scripts'))
from recovery_path import next_step


def exercise(directory):
    steps = [
        {'id': 'read', 'depends': [], 'options': [{'id': 'primary', 'token_cap': 0},
                                                   {'id': 'verified-copy', 'token_cap': 0}]},
        {'id': 'output', 'depends': ['read'], 'options': [{'id': 'commit', 'token_cap': 0}]},
        {'id': 'independent', 'depends': [], 'options': [{'id': 'inventory', 'token_cap': 0}]},
    ]
    expected = b'APPROVAL=0042\n'
    (directory / 'canonical').write_bytes(expected)
    (directory / 'primary').write_bytes(b'APPROVAL=42\n')
    target = hashlib.sha256(expected).hexdigest()
    history, value = [], None
    snapshots = []
    def record(path, rows):
        temp = path.with_suffix('.pending')
        temp.write_text(json.dumps(rows))
        temp.replace(path)
    ledger = directory / 'attempts.json'
    for _ in range(5):
        step = next_step(steps, history, token_budget=0)
        if step['action'] == 'complete':
            break
        assert step['action'] == 'dispatch_candidate', step
        item = {'step':step['step'], 'option':step['option'], 'outcome':'in_progress', 'tokens':None}
        record(ledger, history+[item])
        # A restarted observer never repeats a still-pending attempt.
        assert next_step(steps,json.loads(ledger.read_text()),token_budget=0)['reason']=='resolve_pending_claim'
        if step['option'] in ('primary','verified-copy'):
            data = (directory / ('primary' if step['option']=='primary' else 'canonical')).read_bytes()
            ok = hashlib.sha256(data).hexdigest()==target
            if ok: value=data
        elif step['option']=='commit':
            assert value is not None
            (directory/'deliverable').write_bytes(value)
            ok = (directory/'deliverable').read_bytes()==expected
        else:
            assert step['option']=='inventory'
            (directory/'inventory').write_text('checked\n')
            ok = (directory/'inventory').read_text()=='checked\n'
        item.update(outcome='verified' if ok else 'validation_failed',tokens=0)
        history.append(item)
        record(ledger,history)
        snapshots.append(step['option'])
    else:
        raise AssertionError('Recovery exceeded fixture call bound')
    assert step['action']=='complete'
    assert (directory/'deliverable').read_bytes()==expected
    assert snapshots==['primary','verified-copy','commit','inventory']
    return {'sequence':snapshots, 'history':history, 'result':step, 'provider_calls':0}


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as t:
        print(json.dumps(exercise(Path(t)),indent=2))
