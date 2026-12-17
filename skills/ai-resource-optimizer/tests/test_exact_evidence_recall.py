from pathlib import Path
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from store import Store


class ExactEvidenceRecall(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.project = self.base / "project"
        self.project.mkdir()
        self.state = self.base / "state"
        self.store = Store(str(self.project),self.state)
        self.addCleanup(self.store.db.close)

    def evidence(self, packet):
        return [v for k,v in packet["recall"] if k=="evidence"]

    def test_pilot_small_case_and_legacy_compatibility(self):
        wanted = ["casemir alternate date (inactive): 2026-11-12.",
                  "casemir dispatch date: 2026-11-09."]
        others = ["archive item item000: irrelevant.", "archive item item001: irrelevant."]
        self.store.checkpoint({"requirements":["keep exact format"], "evidence":others+wanted})
        old=self.store.handoff("archive casemir",1024,focused=True)
        actual=self.store.handoff("archive casemir",1024,focused=True,evidence_id="CASEMIR")
        self.assertEqual(set(self.evidence(old)),set(others+wanted))
        self.assertEqual(self.evidence(actual),wanted)
        self.assertEqual(actual["active"],old["active"])
        self.assertEqual(actual["revision"],old["revision"])

    def test_exact_unicode_word_boundary_no_partial_ids_or_case_drift(self):
        wanted = ["पूरा रिकॉर्ड क_०७ सत्यापित है","(CASE_0042): keep leading zeros"]
        self.store.checkpoint({"evidence":wanted+["CASE_00420 no","XCASE_0042 no","CASE_42 no"]})
        self.assertEqual(self.evidence(self.store.handoff("", 1024, evidence_id="case_0042")),[wanted[1]])
        self.assertEqual(self.evidence(self.store.handoff("", 1024, evidence_id="क_०७")),[wanted[0]])

    def test_unknown_no_broad_fallback_but_other_memory_still_matches(self):
        self.store.checkpoint({"constraints":["do not publish"],"decisions":["archive decisions remain authoritative"],"evidence":["archive ordinary record"]})
        data=self.store.handoff("archive",1024,evidence_id="absent")
        self.assertEqual(data["recall"],[["decisions","archive decisions remain authoritative"]])
        self.assertEqual(data["active"]["constraints"],["do not publish"])

    def test_bad_ids_rejected_without_touching_memory(self):
        for bad in ("","alpha beta","../../data","a"*97,"a-b",None,1,True):
            if bad is None: continue
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,"one identifier"):
                self.store.handoff("",512,evidence_id=bad)
        self.assertEqual(self.store.memory()[1],0)

    def test_bounded_duplicate_recall_and_stable_order(self):
        rng=random.Random(677)
        for step in range(36):
            relevant=[f"ID_007 line {j} note" for j in range(6)]
            distract=[f"archive ID_{j:03d} note" for j in range(12) if j!=7]
            rows=relevant+distract+relevant[:2]
            rng.shuffle(rows)
            self.store.checkpoint({"evidence":rows, "constraints":["preserve exact ID"]})
            packet=self.store.handoff("archive",260,evidence_id="ID_007",focused=True)
            expected=list(dict.fromkeys(x for x in rows if "ID_007" in x))
            received=self.evidence(packet)
            self.assertTrue(received)
            self.assertEqual(received,expected[:len(received)])
            self.assertEqual(packet["omitted"],len(expected)-len(received))
            self.assertLessEqual(len(json.dumps(packet,ensure_ascii=False).encode())+len(os.linesep),260)

    def test_cli_prepare_and_handoff(self):
        self.store.checkpoint({"evidence":["ID6 actual","unrelated archive data"]})
        cli=[sys.executable,"-B",str(SCRIPTS/"aroce.py"),"-p",str(self.project),"--state",str(self.state)]
        for command,query in (("prepare","look up one record"),("handoff","")):
            out=subprocess.check_output(cli+[command,query,"--evidence-id","ID6"],text=True)
            result=json.loads(out)
            self.assertEqual(self.evidence(result.get("project_data",result)),["ID6 actual"])
