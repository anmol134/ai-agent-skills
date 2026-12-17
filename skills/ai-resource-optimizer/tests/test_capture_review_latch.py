"""Defensive state-transition tests; no custom child command is executed."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import runner
from store import Store


class CaptureReviewLatch(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)/'project'
        self.root.mkdir()
        self.state=Path(t.name)/'state'
        self.st=Store(str(self.root),self.state)
        self.addCleanup(self.st.db.close)
        self.recipe=dict(id="captured",argv=[sys.executable,"-c","pass"],inputs=[],
                         outputs={"result.json":"json"},timeout=2,retries=4,tool_version="fixture")
        self.failure={"exit_status":125,"capture_review_required":True,"diagnostic":"bounded output review"}
    def row(self):
        return next(x for x in runner.statuses(self.st) if x["id"]=="captured")
    def seed(self, depends=False):
        r=dict(self.recipe,deps=["prereq"] if depends else [])
        batch=([dict(id="prereq",kind="human",instruction="Approve fixture prerequisite")] if depends else [])+[r]
        runner.submit(self.st,batch)
        runner.save(self.st,"captured","failed",1,"test-key",self.failure)
    def assert_latched(self):
        self.assertEqual(self.row(),dict(id="captured",status="failed",attempts=1,result=self.failure))
    def test_no_trust_then_trust_preserves_failure_without_execution(self):
        self.seed()
        with mock.patch.object(runner,"execute") as execute:
            runner.run(self.st)
            self.assert_latched()
            runner.run(self.st,trusted=("captured",))
            execute.assert_not_called()
            self.assert_latched()
    def test_missing_dependency_does_not_erase_capture_review(self):
        self.seed(depends=True)
        with mock.patch.object(runner,"execute") as execute:
            runner.run(self.st,trusted=("captured",))
            execute.assert_not_called()
            self.assert_latched()
    def test_explicit_retry_is_still_available_and_resets_latch(self):
        self.seed()
        runner.run(self.st)
        p=subprocess.run([sys.executable,"-B",str(SCRIPTS/"aroce.py"),"-p",str(self.root),
                          "--state",str(self.state),"retry","captured"],capture_output=True,text=True,timeout=5)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout)["action"],"retry")
        self.assertEqual(self.row(),dict(id="captured",status="queued",attempts=0,result={}))
