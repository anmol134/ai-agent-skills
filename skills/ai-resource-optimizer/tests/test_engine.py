import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
CLI = PKG / "scripts/aroce.py"
sys.path.insert(0, str(PKG / "scripts"))
from store import Store


class Engine(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "project"
        self.root.mkdir()
        (self.root / "README.md").write_bytes(b"alpha\nbeta\n")
        self.common = [sys.executable, str(CLI), "--state", str(self.base / "state"), "-p", str(self.root)]
        self.spec = {'id': 'inspect', 'argv': [sys.executable, '-c', "import json, pathlib; p=pathlib.Path('README.md'); pathlib.Path('size.json').write_text(json.dumps({'bytes':p.stat().st_size}))"], 'inputs': ['README.md'], 'outputs': {'size.json': 'json'}, 'tool_version': 'python3-stdlib-size-v1', 'timeout': 10, 'retries': 1}
        self.trusted = []

    def call(self, *args, rc=0):
        if "run" in args:
            args = [*args, *self.trusted]
        p = subprocess.run([*self.common, *map(str,args)], capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, rc, p.stderr + p.stdout)
        return json.loads(p.stdout or p.stderr)

    def data(self, value):
        path = self.base / "data.json"
        path.write_text(json.dumps(value))
        return path

    def submit(self, *spec):
        self.trusted.extend(v for s in spec if "argv" in s for v in ("--trust-command", s["id"]))
        return self.call("submit", self.data(spec))

    def test_fractional_retry_rejected_before_scheduling(self):
        result = self.call("submit", self.data([dict(self.spec, retries=0.5)]), rc=2)
        self.assertIn("retries", result["error"])
        self.assertEqual(self.call("status"), [])

    def test_cache_and_dependents(self):
        second = dict(self.spec, id="next", deps=["inspect"], inputs=[],
                      argv=[sys.executable,"-c","import shutil; shutil.copy('deps/inspect/size.json','size.json')"])
        self.submit(second, self.spec)
        self.assertEqual([j["status"] for j in self.call("run")], ["done","done"])
        self.assertEqual([j["status"] for j in self.call("run")], ["cached","cached"])
        st = Store(str(self.root), self.base / "state")
        self.addCleanup(st.db.close)
        next((st.base / "blobs").iterdir()).write_text("corruption")
        self.assertEqual(self.call("run")[1]["status"], "done")
        (self.root / "README.md").write_text("new input")
        self.assertEqual([j["status"] for j in self.call("run")], ["done","done"])

    def test_failure_timeout_and_isolation(self):
        bad = dict(self.spec, id="bad", argv=[sys.executable,"-c","import time; time.sleep(10)"], timeout=1)
        self.submit(bad, dict(self.spec,id="child",deps=["bad"]), self.spec)
        jobs = self.call("run", rc=1)
        self.assertEqual([j["status"] for j in jobs], ["failed","blocked","done"])
        self.assertEqual(jobs[0]["attempts"], 2)
        self.assertEqual(jobs[0]["result"]["exit_status"],124)
        self.assertTrue(Path(jobs[0]["result"]["log"]).exists())
        self.assertEqual(self.call("run",rc=1)[0]["attempts"],2)

    def test_cycle_and_paths(self):
        self.call("submit", self.data([dict(self.spec,deps=["inspect"])]), rc=2)
        self.call("submit", self.data([dict(self.spec,inputs=["../outside"])]), rc=2)
        self.assertEqual(self.call("status"), [])

    def test_interrupted_worker(self):
        s = dict(self.spec, argv=[sys.executable,"-c","import time; time.sleep(0.7); open('size.json','w').write('1')"])
        self.submit(s)
        worker = subprocess.Popen([*self.common,"run",*self.trusted],stdout=subprocess.DEVNULL)
        try:
            for _ in range(60):
                if self.call("status")[0]["status"] == "running":
                    break
                time.sleep(.02)
            else:
                self.fail("worker never claimed job")
            worker.kill()
        finally:
            worker.wait(timeout=3)
        j = self.call("run")[0]
        self.assertEqual((j["status"], j["attempts"]), ("done", 2))

    def test_continuity_review_and_recovery(self):
        self.submit(dict(id="draft",kind="ai"), self.spec, dict(self.spec,id="deliver",deps=["draft"]))
        jobs = self.call("--mode","CONTINUITY","run")
        self.assertEqual([j["status"] for j in jobs], ["deferred","done","blocked"])
        self.call("accept","draft","README.md")
        self.assertEqual(self.call("run")[2]["status"], "done")
        (self.root / "README.md").write_text("changed")
        self.assertEqual(self.call("run")[2]["status"], "blocked")
        self.call("checkpoint", self.data({"objective":"old","constraints":["quality"]}))
        self.call("checkpoint", self.data({"objective":"new"}))
        st = Store(str(self.root), self.base / "state")
        self.addCleanup(st.db.close)
        with st.db:
            st.db.execute("UPDATE memory SET body='bad' WHERE id=2")
        self.assertEqual(self.call("resume")["handoff"]["objective"],"old")

    def test_context_and_governor(self):
        self.assertEqual(self.call("index","README.md")["files_hashed"], 1)
        self.assertEqual(self.call("index","README.md")["files_hashed"], 0)
        self.assertEqual(self.call("read","README.md",1,1)["text"], "alpha\n")
        self.assertTrue(self.call("read","README.md",1,1)["duplicate"])
        self.assertEqual(self.call("read","README.md",1,1,"--full")["text"], "alpha\n")
        for _ in range(2):
            self.call("--mode","ECO","route","light","--reserve")
        self.assertEqual(self.call("--mode","ECO","route","light")["route"], "defer")
        self.assertEqual(self.call("--mode","CONTINUITY","route","advanced")["route"], "defer")
        self.call("event","failure","tool-v1")
        self.assertEqual(self.call("event","failure","tool-v1")["occurrences_today"],2)
        d = self.data({"source":"official","measurement_id":"turn-a","input_tokens":30,"model":"sample"})
        self.call("meter",d)
        self.call("meter",d)
        self.assertEqual(self.call("usage")["reported_deltas"]["official"]["input_tokens"],30)

    def test_backup_and_expiry(self):
        self.submit(dict(self.spec,max_age_seconds=0))
        self.assertEqual(self.call("run")[0]["status"], "done")
        self.assertEqual(self.call("run")[0]["status"], "done")
        self.call("checkpoint",self.data({"objective":"recover"}))
        backup = self.base/"backup"
        self.call("backup",backup)
        self.common[3] = str(backup)
        self.assertEqual(self.call("resume")["handoff"]["objective"],"recover")
        original = Store(str(self.root),self.base/"state")
        self.addCleanup(original.db.close)
        restored = Store(str(self.root),backup)
        self.addCleanup(restored.db.close)
        self.assertEqual(sorted(p.name for p in (original.base/"blobs").iterdir()),
                         sorted(p.name for p in (restored.base/"blobs").iterdir()))

    def test_routing_and_exhaustion(self):
        self.assertEqual(self.call("route","validate JSON")["route"],"local")
        self.assertEqual(self.call("route","approve final edit")["route"],"human")
        self.assertEqual(self.call("route","diagnose race","--complex")["effort"],"High")
        st = Store(str(self.root),self.base/"state")
        self.addCleanup(st.db.close)
        with st.db:
            st.event("official_limits",{"primary":{"usedPercent":100,"resetsAt":time.time()+600}})
        self.assertEqual(self.call("route","draft a brief")["route"],"defer")

    def test_default_demo_boundaries(self):
        safe = {"id":"safe","operation":"readme-size"}
        self.call("submit", self.data([safe, self.spec]))
        jobs = self.call("run")
        self.assertEqual([j["status"] for j in jobs], ["done", "blocked"])
        self.assertEqual(self.call("run")[0]["status"], "cached")
        self.call("submit", self.data([dict(safe, id="other", inputs=["other.txt"])]), rc=2)
        unrelated = self.base / "unrelated.txt"
        unrelated.write_text("fixture")
        readme = self.root / "README.md"
        readme.unlink()
        readme.symlink_to(unrelated)
        self.assertEqual(self.call("run",rc=1)[0]["status"],"failed")
        readme.unlink()
        os.link(unrelated, readme)
        self.assertEqual(self.call("run",rc=1)[0]["status"],"failed")
        self.assertEqual(unrelated.read_text(),"fixture")

    def test_install_rollback(self):
        import shutil
        repo = PKG.parents[1]
        checkout = self.base / "clean checkout"
        shutil.copytree(repo, checkout, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        home = self.base / "home"
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), AROCE_MODE="ECO")
        env.pop("AROCE_STATE", None)
        env.pop("AROCE_PROJECTS", None)
        catalog = home / ".agents/skills"
        link = catalog / PKG.name
        def invoke(script, expected=0):
            proc = subprocess.run([sys.executable, str(checkout/"scripts"/script)], env=env, capture_output=True)
            self.assertEqual(proc.returncode, expected, proc.stderr)
        invoke("install.py")
        invoke("install.py")
        cli = link / "scripts/aroce.py"
        args = [sys.executable, str(cli), "-p", str(checkout/"examples/notes")]
        subprocess.run([*args, "submit", str(link/"examples/jobs.json")], env=env, check=True, capture_output=True)
        jobs = json.loads(subprocess.check_output([*args, "run"], env=env))
        self.assertEqual(jobs[0]["status"], "done")
        invoke("uninstall.py")
        invoke("uninstall.py")
        self.assertFalse(os.path.lexists(link))
        self.assertTrue((home/".local/state/aroce").is_dir())
        link.mkdir()
        invoke("install.py", 1)
        invoke("uninstall.py", 1)
        self.assertTrue(link.is_dir())

if __name__ == "__main__":
    unittest.main()
