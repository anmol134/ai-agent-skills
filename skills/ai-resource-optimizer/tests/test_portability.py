import hashlib
import json
import os
import platform
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "scripts"))
from evidence import source
from portability import executable, windows_relative, worker_lock
from store import Store


class Portability(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "notes café"
        self.root.mkdir()

    def test_windows_path_grammar(self):
        for name in ("C:escape","D:/elsewhere","//server/share/item","/root",r"a\..\outside",
                     "NUL.txt","con .ini","dir/COM¹","file:stream","name.","name "):
            with self.subTest(name=name), self.assertRaises(ValueError):
                windows_relative(name)
        self.assertEqual(windows_relative(r"répertoire\notes 2.md").parts, ("répertoire","notes 2.md"))

    def test_real_volume_identity_and_line_endings(self):
        path = self.root/"Notes.md"
        data = "café\r\nsecond\n".encode()
        path.write_bytes(data)
        store = Store(str(self.root),self.base/"state")
        self.addCleanup(store.db.close)
        read = store.context(path.name,1,2,100,True)
        self.assertEqual(read["sha256"],hashlib.sha256(data).hexdigest())
        self.assertEqual(read["text"].encode(),data)
        alias = self.root/"notes.md"
        if alias.exists():
            self.assertTrue(path.samefile(alias))
            self.assertEqual(store.context(alias.name,1,2,100,True)["text"],read["text"])
        else:
            alias.write_text("different")
            self.assertNotEqual(store.context(alias.name,1,1,100,True)["sha256"],read["sha256"])

    def test_custom_install_and_collision(self):
        repo = PACKAGE.parents[1]
        catalog = self.root / "skill catalog"
        def invoke(script, expected=0):
            result = subprocess.run([sys.executable, repo/"scripts"/script, "--skills-dir", catalog],
                                    capture_output=True, timeout=15)
            self.assertEqual(result.returncode, expected, result.stderr)
        invoke("install.py")
        link = catalog / PACKAGE.name
        self.assertTrue(link.samefile(PACKAGE))
        invoke("install.py")
        invoke("uninstall.py")
        invoke("uninstall.py")
        self.assertFalse(os.path.lexists(link))
        link.mkdir()
        sentinel = link / "private"
        sentinel.write_bytes(b"retain")
        invoke("install.py", 1)
        invoke("uninstall.py", 1)
        self.assertEqual(sentinel.read_bytes(), b"retain")

    def test_unicode_recipe_and_literal_arguments(self):
        cli = PACKAGE / "scripts/aroce.py"
        def call(*args):
            return json.loads(subprocess.check_output([sys.executable, cli, "--state",
                              self.base/"state", "-p",self.root,*args],timeout=20))
        literal = "café & echo $HOME %PATH% | <test>"
        command = "import pathlib,sys; pathlib.Path('result').write_bytes(sys.argv[1].encode())"
        recipe = dict(id="literal", argv=[sys.executable,"-c",command,literal],
                      inputs=[], outputs={"result":"sha256:"+hashlib.sha256(literal.encode()).hexdigest()},
                      tool_version="fixture")
        path = self.base/"recette.json"
        path.write_text(json.dumps([recipe],ensure_ascii=False),encoding="utf-8")
        call("submit",path)
        self.assertEqual(call("run")[0]["status"],"blocked")
        self.assertEqual(call("run","--trust-command","literal")[0]["status"],"done")

    def test_worker_contention(self):
        with worker_lock(self.root):
            with self.assertRaises(OSError), worker_lock(self.root):
                self.fail("concurrent worker entered")
        with worker_lock(self.root):
            self.assertTrue((self.root/"worker.lock").is_file())

    def test_supervisor_cleans_descendants(self):
        marker = self.root/"unexpected.txt"
        delayed = "import pathlib,sys,time; time.sleep(1.3); pathlib.Path(sys.argv[1]).touch()"
        parent = ("import subprocess,sys; "
                  "subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2]])")
        proc = subprocess.run([sys.executable, PACKAGE/"scripts/supervise.py","5",sys.executable,
                               "-c",parent,delayed,str(marker)],timeout=7)
        self.assertEqual(proc.returncode,0)
        time.sleep(1.5)
        self.assertFalse(marker.exists())

    @unittest.skipUnless(os.name=="nt","requires native Windows file sharing and junctions")
    def test_native_reparse_lock_and_programs(self):
        import _winapi
        folder = self.root/"junction"
        _winapi.CreateJunction(str(self.base),str(folder))
        (self.base/"private").write_bytes(b"private")
        with self.assertRaises((ValueError,OSError)), source(self.root,"junction/private"):
            self.fail("junction traversal")
        with (self.root/"busy").open("wb") as writer:
            writer.write(b"pending")
            with self.assertRaises(OSError), source(self.root,"busy"):
                self.fail("active writer was accepted")
        for name in ("tool.cmd","tool.bat","script.ps1","script.py"):
            with self.assertRaises(ValueError):
                executable(name)
        self.assertTrue(Path(executable(sys.executable)).samefile(sys.executable))

    def test_published_checkpoint_schema_roundtrip(self):
        # Use the published state implementation on all runners, including Windows
        # where v0.2.0's POSIX-dependent CLI could not start.
        old = self.base/"baseline"
        (old/"scripts").mkdir(parents=True)
        (old/"adapters").mkdir()
        ref = "7659937580dc8bd895a8fc7c4f784a1ffb441fff"
        if not (PACKAGE.parents[1]/".git").exists():
            self.skipTest("published source comparison requires a Git checkout")
        for name in ("scripts/store.py","scripts/evidence.py","adapters/projects.json"):
            (old/name).write_bytes(subprocess.check_output(
                ["git","show",f"{ref}:skills/ai-resource-optimizer/{name}"],cwd=PACKAGE))
        script = ("from store import Store; import sys; s=Store(sys.argv[1],sys.argv[2]); "
                  "print(s.checkpoint({'objective':'old'})['objective'] if sys.argv[3]=='write' "
                  "else s.memory()[0]['objective']); s.db.close()")
        def legacy(action):
            return subprocess.check_output([sys.executable,"-c",script,str(self.root),
                                          str(self.base/"state"),action],cwd=old/"scripts",text=True).strip()
        self.assertEqual(legacy("write"),"old")
        st = Store(str(self.root),self.base/"state")
        try:
            self.assertEqual(st.memory()[0]["objective"],"old")
            st.checkpoint({"objective":"updated"})
        finally:
            st.db.close()
        self.assertEqual(legacy("read"),"updated")


if __name__=="__main__":
    with sqlite3.connect(":memory:") as db:
        try:
            db.execute("CREATE VIRTUAL TABLE probe USING fts5(body)")
            fts = True
        except sqlite3.OperationalError as err:
            if "no such module: fts5" not in str(err):
                raise
            fts = False
    print(json.dumps(dict(os=platform.platform(),architecture=platform.machine(),
                          python=platform.python_version(),sqlite=sqlite3.sqlite_version,fts5=fts)))
