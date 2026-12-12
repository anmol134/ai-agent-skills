"""Offline paired benchmark. Supply a separate checkout of v0.1.0."""
import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CLI = Path("skills/ai-resource-optimizer/scripts/aroce.py")


def invoke(repo, root, state, *args):
    start = time.perf_counter()
    data = subprocess.check_output([sys.executable, "-B", repo/CLI, "--mode","ECO","-p",root,
                                    "--state",state,*args])
    return json.loads(data), dict(bytes=len(data), ms=round((time.perf_counter()-start)*1000,2))


def paired(old, base):
    root = base / "fixture"
    root.mkdir()
    state = base / "state"
    fixtures = ["guide.md","render.txt","settings.py"]
    critical = ["MUST retain labels ID_27","MUST export video 24fps","MUST set timeout_seconds = 45"]
    for name, constraint in zip(fixtures,critical):
        (root/name).write_text(("synthetic reference material for the fixture\n"*111)+constraint+"\n")
    results = {"native_whole_bytes":sum((root/name).stat().st_size for name in fixtures)}
    # Unknown line numbers: the baseline walks all windows; the rg control knows the keyword.
    for label,repo in (("baseline",old),("candidate",REPO)):
        for phase in ("cold","warm"):
            if label=="candidate":
                view, stats = invoke(repo,root,state/label,"search","MUST",*fixtures)
                if phase=="cold":
                    assert all(any(value in x["text"] for x in view["passages"]) for value in critical)
                else:
                    assert len(view["passages"])==3 and all(x["duplicate"] for x in view["passages"])
            else:
                stats=dict(ms=0,bytes=0)
                for name, constraint in zip(fixtures,critical):
                    parts=[]
                    for start in (1,57):
                        data, cost=invoke(repo,root,state/label,"read",name,str(start),str(start+55))
                        for key in stats:
                            stats[key]+=cost[key]
                        if phase=="cold":
                            parts.append(data["text"])
                        else:
                            assert data["duplicate"]
                    if phase=="cold":
                        assert constraint in "".join(parts)
            results[label+"_"+phase]=stats
        _, results[label+"_known_line"]=invoke(repo,root,state/label,"read","guide.md","112","112","--full")
    import shutil
    if shutil.which("rg"):
        data=subprocess.check_output(["rg","-n","MUST",*fixtures],cwd=root)
        assert all(value.encode() in data for value in critical)
        results["rg_bytes"]=len(data)
    # Large cold and warm corpus: documents, source, and generated media manifests.
    large = [f"manifest-{n:02}.txt" for n in range(48)]
    for n, name in enumerate(large):
        body = ("frame metadata, sample attributes, stable fixture\n"*2048)
        if n==47:
            body += "RELEASE_MARKER frame_id=Z82\n"
        (root/name).write_text(body)
    results["large_source_bytes"]=sum((root/name).stat().st_size for name in large)
    for phase in ("cold","warm"):
        view, results["large_"+phase]=invoke(REPO,root,state/"large","search","RELEASE_MARKER",*large)
        assert len(view["passages"])==1
        if phase=="cold":
            assert "frame_id=Z82" in view["passages"][0]["text"]
        else:
            assert view["passages"][0]["duplicate"] and view["indexed_files"]==0
    # Reopen the baseline database with the candidate, then exercise original recovery.
    patch=root/"patch.json"
    patch.write_text('{"objective":"resume demo"}')
    invoke(old,root,state/"migration","checkpoint",patch)
    invoke(REPO,root,state/"migration","search","MUST",*fixtures)
    view,_=invoke(old,root,state/"migration","resume")
    assert view["handoff"]["objective"]=="resume demo"
    for label,repo in (("baseline",old),("candidate",REPO)):
        for code in (0,3):
            script="import sys; print('20%\\n'*2000); print('WARNING src/demo.py'); print('Next: review'); "
            if code:
                script+="print('Traceback\\n  frame\\nAssertionError: expected 7'); "
            script+=f"sys.exit({code})"
            spec=[dict(id="build",argv=[sys.executable,"-c",script],inputs=[],outputs={"out.txt":"nonempty"},
                       tool_version="fixture",timeout=10)]
            # Successful command also produces its declared artifact.
            spec[0]["argv"][2]="open('out.txt','w').write('ok'); "+script
            recipe=root/"jobs.json"
            recipe.write_text(json.dumps(spec))
            folder=state/(label+str(code))
            invoke(repo,root,folder,"submit",recipe)
            proc=subprocess.run([sys.executable,"-B",repo/CLI,"--state",folder,"-p",root,
                                 "run","--trust-command","build"],capture_output=True)
            job=json.loads(proc.stdout)[0]
            row=job["result"]
            assert row["exit_status"]==code and job["status"]==("failed" if code else "done"),job
            raw=Path(row["log"]).read_bytes()
            essentials=["WARNING src/demo.py","Next: review"]+(["Traceback","  frame","AssertionError: expected 7"] if code else [])
            payload=json.dumps(row).encode()
            results[f"{label}_log_exit_{code}"]=dict(raw=len(raw),returned=len(proc.stdout),
                preserved=sum(value.encode() in payload for value in essentials),expected=len(essentials))
    return results


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline",type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(paired(args.baseline.resolve(),Path(tmp)),indent=2))
