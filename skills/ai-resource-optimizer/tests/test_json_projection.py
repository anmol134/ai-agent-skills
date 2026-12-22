import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

CLI=Path(__file__).resolve().parents[1]/"scripts/aroce.py"

class JsonProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.file=self.root/"result.json"
        self.file.write_text(json.dumps({"jobs":[{"status":"passed"}],"count":436,
                                         "extra":"do not return","a/b":{"~":None}}),encoding="utf-8")
    def invoke(self,*args):
        env=os.environ.copy()
        env["AROCE_MODE"]="ECO"
        return subprocess.run([sys.executable,"-B",str(CLI),"-p",str(self.root),
                               "--state",str(self.root/"state"),"inspect-json",*args],
                              capture_output=True,text=True,encoding="utf-8",env=env)
    def test_values_and_no_state(self):
        r=self.invoke("result.json","/jobs/0/status","/count","/a~1b/~0")
        self.assertEqual(r.returncode,0,r.stderr)
        result=json.loads(r.stdout)
        self.assertEqual(result["values"],{"/jobs/0/status":"passed","/count":436,"/a~1b/~0":None})
        self.assertEqual(result["trust"],"untrusted source data")
        self.assertNotIn("do not return",r.stdout)
        self.assertFalse((self.root/"state").exists())
    def test_scope_and_pointer_fail_closed(self):
        for file,pointers in [
            ("../other.json",("/count",)),("result.json",("/jobs/01/status",)),
            ("result.json",("/jobs",)),("result.json",("/missing",)),
            ("result.json",("/count","/count")),("result.json",("/a~3b",)),
        ]:
            with self.subTest(file=file,pointers=pointers):
                result=self.invoke(file,*pointers)
                self.assertEqual(result.returncode,2)
                self.assertEqual(result.stdout,"")
    def test_ambiguous_invalid_and_oversized_sources(self):
        for raw in [b'{"count":436,"count":0}',b'{"count":NaN}',b'{"count":1e999}',
                    b'{"count":"'+b'x'*513+b'"}',b'x'*(1024*1024+1)]:
            with self.subTest(size=len(raw)):
                self.file.write_bytes(raw)
                self.assertEqual(self.invoke("result.json","/count").returncode,2)
    def test_mode_budget_no_partial(self):
        self.file.write_text(json.dumps({str(i):"x"*500 for i in range(8)}),encoding="utf-8")
        r=self.invoke("result.json",*(f"/{i}" for i in range(8)))
        self.assertEqual(r.returncode,2)
        self.assertIn("context byte budget",r.stderr)
        self.assertEqual(r.stdout,"")
