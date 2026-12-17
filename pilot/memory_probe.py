"""Deterministic local recall precision and data-size/CPU probe, not token use."""
import argparse
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time
import tracemalloc


def measure(root, focused=False):
    sys.path.insert(0,str(root/'skills/ai-resource-optimizer/scripts'))
    from store import Store
    with tempfile.TemporaryDirectory() as temporary:
        project=Path(temporary)/'project'
        project.mkdir()
        state=Store(str(project),Path(temporary)/'state')
        records=[f"anchor family{i:04d} decision verified " + 'summary '*12 for i in range(800)]
        prefix=['Never publish from this fixture.','Keep original decisions verbatim.']
        state.checkpoint({'evidence':records,'constraints':prefix})
        query_ids=range(0,800,17)
        samples=[]; sizes=[]; hits=returned=0
        tracemalloc.start()
        for i in query_ids:
            start=time.process_time_ns()
            result=state.handoff(f'anchor family{i:04d}',512,selective=True,
                                 **({'focused':True} if focused else {}))
            samples.append(time.process_time_ns()-start)
            assert result['active']['constraints']==prefix
            sizes.append(len(json.dumps(result,ensure_ascii=False).encode())+1)
            recall=[v for k,v in result['recall'] if k=='evidence']
            hits+=records[i] in recall
            returned+=len(recall)
        _, peak=tracemalloc.get_traced_memory()
        tracemalloc.stop()
        state.db.close()
    return {'queries':len(samples),'relevant_hits':hits,'returned_entries':returned,
            'precision':hits/returned if returned else None,'recall':hits/len(samples),
            'max_packet_bytes':max(sizes),'query_cpu_ms_median':statistics.median(samples)/1e6,
            'peak_traced_bytes':peak,'token_measurement':None}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--checkout',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--focused',action='store_true')
    args=p.parse_args()
    print(json.dumps(measure(args.checkout.resolve(), args.focused),indent=2))
