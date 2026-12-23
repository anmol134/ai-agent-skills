import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT=pathlib.Path(__file__).resolve().parents[1]/"scripts"
sys.path.insert(0,str(ROOT))
import runner
from store import Store
from supervise import LOG_LIMIT_EXIT, TRUNCATED, TIMEOUT


class BoundedCapture(unittest.TestCase):
    def invoke(self, body, limit=32, timeout=2):
        prelude=("import sys;sys.path.insert(0,sys.argv[1]);"
                 "from supervise import run;sys.exit(run([sys.executable,'-c',sys.argv[2]],float(sys.argv[4]),int(sys.argv[3])))")
        return subprocess.run([sys.executable,"-B","-c",prelude,str(ROOT),body,str(limit),str(timeout)],
                              capture_output=True,timeout=8)

    def test_small_merged_output_preserved(self):
        p=self.invoke("import sys;sys.stdout.buffer.write(b'one\\n');sys.stdout.buffer.flush();sys.stderr.buffer.write(b'two\\n');sys.stderr.buffer.flush()")
        self.assertEqual((p.returncode,p.stdout,p.stderr),(0,b"one\ntwo\n",b""))

    def test_exact_boundary_is_not_truncation(self):
        p=self.invoke("print('b'*32,end='')")
        self.assertEqual((p.returncode,p.stdout),(0,b"b"*32))

    def test_one_byte_over_stops_with_one_bounded_marker(self):
        p=self.invoke("print('b'*33,end='')")
        self.assertEqual((p.returncode,p.stdout),(LOG_LIMIT_EXIT,b"b"*32+TRUNCATED))

    def test_timeout_still_reports_failure(self):
        p=self.invoke("import sys,time; sys.stdout.buffer.write(b'start\\n');sys.stdout.buffer.flush();time.sleep(2)",timeout=.5)
        self.assertEqual(p.returncode,124)
        self.assertEqual(p.stdout,b"start\n"+TIMEOUT)

    def test_child_exit_cannot_claim_supervisor_code(self):
        for code in (125,126):
            with self.subTest(code=code):
                p=self.invoke(f"raise SystemExit({code})")
                self.assertEqual(p.returncode,1)
                self.assertIn(f"child exit {code}".encode(),p.stdout)

    def test_capture_failure_is_not_retried_or_cached(self):
        with tempfile.TemporaryDirectory() as name:
            base=pathlib.Path(name); project=base/"project";project.mkdir()
            store=Store(str(project),base/"state")
            try:
                recipe=dict(id="small",argv=[sys.executable,"-c","pass"],inputs=[],outputs={"result.json":"json"},timeout=2,retries=4,tool_version="fixture")
                runner.submit(store,[recipe])
                with mock.patch.object(runner.subprocess,"run") as head,mock.patch.object(runner.subprocess,"call",return_value=LOG_LIMIT_EXIT) as supervised:
                    head.return_value.stdout=b""
                    row=lambda:store.db.execute("select * from jobs where id='small'").fetchone()
                    self.assertIsNone(runner.execute(store,recipe,{},row()))
                    self.assertIsNone(runner.execute(store,recipe,{},row()))
                    self.assertEqual(supervised.call_count,1)
                    self.assertEqual(row()["attempts"],1)
                    self.assertTrue(json.loads(row()["result"])["capture_review_required"])
                    self.assertEqual(store.db.execute("select count(*) from cache").fetchone()[0],0)
            finally:
                store.db.close()
