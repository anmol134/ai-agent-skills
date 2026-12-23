import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"pilot"))
from blind_review import export_review, report, verify_grades
from six_arm import commitment, design

KEY = bytes(range(32))


class BlindReview(unittest.TestCase):
    def setUp(self):
        self.material = {"h": {"prompt": "Write one fictional release note.",
                               "rubric": "Clear limitation and plain language."},
                         "m": {"prompt": "Write a short heading.",
                               "rubric": "Heading is clear and short."}}
        self.frozen = design([
            {"id": "h", "sha256": commitment(self.material["h"]), "scoring": "human"},
            {"id": "m", "sha256": commitment(self.material["m"]), "scoring": "model_judgment"},
            {"id": "o", "sha256": commitment("fictional exact label"), "scoring": "objective"}],
            training_digests=[], repeats=3, seed=11, basic="basic-test", advanced="advanced-test")
        self.rows = []
        for row in self.frozen["manifest"]["trials"]:
            status = "timeout" if row["task"] == "h" and row["arm"] == "B" and row["repeat"] == 2 else "completed"
            self.rows.append(dict(row, status=status, raw_answer="A new report is ready for review.",
                runtime_advanced_assistance=False, gross_input_tokens=15))

    def export(self, kind="human"):
        return export_review(self.frozen, self.rows, self.material, kind=kind, secret=KEY)

    def grade(self, packet):
        return {"batch": packet["batch"], "packet_digest": commitment(packet), "kind": packet["kind"],
                "grader": "fixture", "grades": [{"label": row["label"], "quality_pass": True,
                                                "critical_pass": True} for row in packet["items"]]}

    def test_projection_randomness_and_separate_kinds(self):
        p, private = self.export()
        q, _ = self.export()
        model, _ = self.export("model_judgment")
        self.assertEqual(len(p["items"]),17)
        self.assertEqual(len(model["items"]),18)
        self.assertEqual(set(p), {"batch","kind","items","version"})
        self.assertTrue(all(set(r)=={"label","answer","rubric","prompt"} for r in p["items"]))
        self.assertTrue({r["label"] for r in p["items"]}.isdisjoint(r["label"] for r in q["items"]))
        self.assertNotIn("raw_answer", str(private))
        self.assertNotIn("advanced-test", str(p))

    def test_seal_does_not_allow_changed_mapping_packet_or_grader_mode(self):
        p, m = self.export()
        grades=self.grade(p)
        changed=copy.deepcopy(m)
        next(iter(changed["data"]["mapping"].values()))["model"]="replacement"
        with self.assertRaisesRegex(ValueError,"integrity"):
            verify_grades(p,changed,grades,secret=KEY)
        changed=copy.deepcopy(p)
        changed["items"][0]["answer"]="different answer"
        with self.assertRaisesRegex(ValueError,"changed"):
            verify_grades(changed,m,grades,secret=KEY)
        altered=dict(grades,kind="model_judgment")
        with self.assertRaisesRegex(ValueError,"mismatch"):
            verify_grades(p,m,altered,secret=KEY)

    def test_duplicate_missing_and_wrong_type_fail_closed(self):
        p,m=self.export()
        for case in ("missing","duplicate","not_bool","untagged"):
            grades=self.grade(p)
            if case=="missing": grades["grades"].pop()
            if case=="duplicate": grades["grades"][-1]=grades["grades"][0]
            if case=="not_bool": grades["grades"][0]["quality_pass"]=1
            if case=="untagged": grades["grades"][0]["label"]="0"*64
            with self.subTest(case=case),self.assertRaises(ValueError):
                verify_grades(p,m,grades,secret=KEY)

    def test_mix_scoring_methods_without_relabeling_failure(self):
        receipts=[]
        for kind in ("human","model_judgment"):
            p,m=self.export(kind)
            receipts.append(verify_grades(p,m,self.grade(p),secret=KEY))
        base=[]
        for r in self.rows:
            if r["scoring"]=="objective":
                base.append(dict(r,quality_pass=(r["arm"]=="B"),critical_pass=True))
            elif r["status"]!="completed":
                base.append(r)
        result=report(self.frozen,base,receipts)
        self.assertEqual(result["observed"],54)
        self.assertEqual(result["statuses"],{"completed":53,"timeout":1})
        self.assertEqual(result["paired_diagnostics"]["human"]["arms"]["B"]["passes"],2)
        self.assertEqual(result["paired_diagnostics"]["objective"]["arms"]["B"]["passes"],3)
        self.assertEqual(result["paired_diagnostics"]["model_judgment"]["arms"]["B"]["passes"],3)
        self.assertFalse(result["release_efficacy_established"])
        with self.assertRaisesRegex(ValueError,"another frozen"):
            report(dict(self.frozen,sha256="0"*64),base,receipts)
        with self.assertRaisesRegex(ValueError,"separate review"):
            report(self.frozen,self.rows,receipts)

    def test_bad_schedule_mode_and_key_rejected(self):
        with self.assertRaises(ValueError):
            self.export("objective")
        with self.assertRaises(ValueError):
            export_review(self.frozen,self.rows+[self.rows[0]],self.material,kind="human",secret=KEY)
        p,m=self.export()
        with self.assertRaises(ValueError):
            verify_grades(p,m,self.grade(p),secret=bytes(32))


    def test_review_material_and_submission_are_bound_to_original_batch(self):
        changed=copy.deepcopy(self.material)
        changed["h"]["rubric"]="Apply a different criterion."
        with self.assertRaisesRegex(ValueError,"frozen item"):
            export_review(self.frozen,self.rows,changed,kind="human",secret=KEY)
        first,m1=self.export()
        second,m2=self.export()
        with self.assertRaisesRegex(ValueError,"mismatch"):
            verify_grades(second,m2,self.grade(first),secret=KEY)
