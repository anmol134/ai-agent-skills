"""Verified pagination contract for budget-limited evidence reads."""
import tempfile
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from evidence import passages
from store import Store

class SearchBudgetResume(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        self.project = d/"project"
        self.project.mkdir()
        self.store = Store(str(self.project),d/"state")
        self.addCleanup(self.store.db.close)
        block = ["amber amber small"] + [""]*7
        next_block = ["amber archive " + "j"*200] + [""]*7
        (self.project/"guide.txt").write_text("\n".join(block+next_block),encoding="utf8")

    def test_budget_stop_resumes_first_unread_match_in_both_routes(self):
        for auto, fallback in ((False,False),(True,False),(False,True)):
            with self.subTest(auto=auto,fallback=fallback):
                def run(budget, offset=0):
                    return passages(self.store,["guide.txt"],"amber",budget,
                                    full=True,offset=offset,auto=auto,fallback=fallback)
                expected=run(1024)
                self.assertEqual([x["start"] for x in expected["passages"]],[1,9])
                page=run(60)
                self.assertIn("text",page["passages"][0])
                self.assertIn("required_bytes",page["passages"][1])
                self.assertTrue(page["more"])
                self.assertEqual(page["next_offset"],1)
                rest=run(1024,page["next_offset"])
                self.assertEqual(rest["passages"],expected["passages"][1:])
                self.assertFalse(rest["more"])
                self.assertIsNone(rest["next_offset"])

    def test_empty_delivery_cannot_advance_a_cursor(self):
        for opt in (False,True):
            with self.subTest(auto=opt):
                a=passages(self.store,["guide.txt"],"amber",1,full=True,auto=opt)
                self.assertEqual(a["evidence_bytes"],0)
                self.assertEqual(a["next_offset"],0)
                self.assertIn("required_bytes",a["passages"][0])
