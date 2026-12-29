#!/usr/bin/env python3
"""Two-minute local v0.4.0 trial; no existing skill, state, or provider touched."""
import hashlib,json,os,pathlib,subprocess,sys,tempfile,zipfile
SHA="516aa1f2294677508144d086e52e81b95ce80c6d89a078a5c3552a71824f03e9"
def digest(b):return hashlib.sha256(b).hexdigest()
def main():
    if os.name!="posix":
        raise SystemExit("This disposable trial script supports macOS and Linux. See the installation guide for Windows.")
    if sys.version_info[:2] not in ((3,11),(3,12)):
        raise SystemExit("Use CPython 3.11 or 3.12, for example: python3.12 try_aroce_v040.py AROCE-v0.4.0.zip")
    if len(sys.argv)!=2:raise SystemExit("Usage: python3.12 try_aroce_v040.py AROCE-v0.4.0.zip")
    archive=pathlib.Path(sys.argv[1]).resolve()
    if digest(archive.read_bytes())!=SHA:raise SystemExit("Public release checksum mismatch. Stop; download the official v0.4.0 asset.")
    with tempfile.TemporaryDirectory(prefix="aroce-local-trial-") as td:
        root=pathlib.Path(td).resolve();release=root/"release";catalog=root/"skills";state=root/"state";home=root/"home";home.mkdir()
        with zipfile.ZipFile(archive) as z:z.extractall(release)
        for line in (release/"MANIFEST.sha256").read_text().splitlines():
            want,name=line.split(None,1)
            if digest((release/name.strip()).read_bytes())!=want:raise SystemExit("Internal manifest mismatch.")
        env={"HOME":str(home),"PATH":os.environ.get("PATH","/usr/bin:/bin"),"PYTHONUTF8":"1","PYTHONDONTWRITEBYTECODE":"1","AROCE_MODE":"ECO","AROCE_STATE":str(state)}
        cli="skills/ai-resource-optimizer/scripts/aroce.py"
        def run(*args):
            result=subprocess.run([sys.executable,"-B",*args],cwd=release,env=env,capture_output=True,text=True,timeout=20)
            if result.returncode:raise RuntimeError(result.stderr.strip())
            return result.stdout
        registered=False
        try:
            run("scripts/install.py","--skills-dir",str(catalog));registered=True
            run(cli,"-p","examples/notes","submit","skills/ai-resource-optimizer/examples/jobs.json")
            jobs=json.loads(run(cli,"-p","examples/notes","run"));again=json.loads(run(cli,"-p","examples/notes","run"))
            print("1. Local job:",jobs[0]["status"]," | repeat:",again[0]["status"]," | human review:",again[1]["status"])
            project=root/"sample";project.mkdir()
            report={"summary":{"status":"pass","passed":32},"tests":[{"id":i,"log":"Synthetic execution note "*12} for i in range(32)]}
            j=json.dumps(report).encode();(project/"report.json").write_bytes(j)
            src=("# Sample source; never executed\n\nclass Example:\n    def check(self):\n        return 42\n\n"+"\n".join(f"def helper_{i}():\n    return 'synthetic helper {i}'\n" for i in range(32))).encode();(project/"module.py").write_bytes(src)
            out=run(cli,"-p",str(project),"inspect-json","report.json","/summary/status","/summary/passed");val=json.loads(out);assert val["values"]=={"/summary/status":"pass","/summary/passed":32} and val["sha256"]==digest(j)
            print("2. Exact JSON fields:",val["values"],f" | full file {len(j)} B; projection {len(out.encode())} B")
            out=run(cli,"-p",str(project),"inspect-python","module.py","Example.check");val=json.loads(out);assert val["sha256"]==digest(src) and val["symbols"][0]["text"]=="    def check(self):\n        return 42\n"
            print("3. Exact Python symbol:",val["symbols"][0]["symbol"],f" | full file {len(src)} B; projection {len(out.encode())} B")
            run(cli,"-p","examples/notes","checkpoint","skills/ai-resource-optimizer/examples/checkpoint.json","--receipt")
            run(cli,"-p","examples/notes","backup",str(root/"backup"))
            snap=json.loads(run(cli,"--state",str(root/"backup"),"-p","examples/notes","resume"))
            print("4. Recovered checkpoint:",snap["revision"]," |",snap["handoff"]["objective"])
        finally:
            if registered:
                run("scripts/uninstall.py","--skills-dir",str(catalog))
                print("5. Isolated registration removed; temporary trial cleaned automatically. No real project or provider used.")
if __name__=="__main__":main()
