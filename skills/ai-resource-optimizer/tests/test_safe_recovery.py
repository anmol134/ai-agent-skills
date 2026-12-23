from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from adaptive_runtime import plan, recover_scoped
from recovery_path import next_step
from test_adaptive_runtime import fixture


class SafeRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.steps = [
            dict(id="analyze",depends=[],options=[dict(id="main",token_cap=30),
                                                 dict(id="fallback",token_cap=22)]),
            dict(id="deliver",depends=["analyze"],options=[dict(id="write",token_cap=0)]),
            dict(id="backup",depends=[],options=[dict(id="save",token_cap=0)])]

    def r(self, log, budget=100):
        return next_step(self.steps, log, token_budget=budget)

    def item(self, step, option, outcome, tokens):
        return dict(step=step,option=option,outcome=outcome,tokens=tokens)

    def test_recovery_runs_through_to_destination(self):
        outcome=[("analyze","main","validation_failed",20),("analyze","fallback","verified",15),
                 ("deliver","write","verified",0),("backup","save","verified",0)]
        log=[]
        for step, option, result, usage in outcome:
            recommended=self.r(log)
            self.assertEqual((recommended["action"],recommended["step"],recommended["option"]),
                             ("dispatch_candidate",step,option))
            log.append(self.item(step,option,result,usage))
        self.assertEqual(self.r(log)["action"],"complete")
        self.assertEqual(self.r(log)["remaining_tokens"],65)

    def test_exhaustion_preserves_independent_work(self):
        log=[self.item("analyze","main","timeout",15),self.item("analyze","fallback","unavailable",2)]
        self.assertEqual(self.r(log)["step"],"backup")
        log.append(self.item("backup","save","verified",0))
        out=self.r(log)
        self.assertEqual(out["blocked"],{"analyze":"no_authorized_strategy_left","deliver":"prerequisite_not_verified"})

    def test_missing_usage_does_not_authorize_spend(self):
        log=[self.item("analyze","main","timeout",None)]
        self.assertEqual(self.r(log)["option"],"save")
        self.assertIsNone(self.r(log)["remaining_tokens"])

    def test_permission_failure_does_not_switch_route_to_bypass(self):
        log=[self.item("analyze","main","permission_denied",0),self.item("backup","save","verified",0)]
        self.assertEqual(self.r(log)["blocked"]["analyze"],"permission_denied")

    def test_pending_crash_requires_reconciliation(self):
        record=self.item("analyze","main","in_progress",None)
        self.assertEqual(self.r([record])["reason"],"resolve_pending_claim")
        with self.assertRaises(ValueError):
            self.r([record,self.item("analyze","fallback","verified",1)])

    def test_repeated_attempt_and_dependency_violation_rejected(self):
        r=self.item("analyze","main","timeout",1)
        with self.assertRaises(ValueError):
            self.r([r,r])
        with self.assertRaises(ValueError):
            self.r([self.item("deliver","write","verified",0)])

    def test_cycles_and_bad_caps_rejected(self):
        with self.assertRaises(ValueError):
            next_step([dict(id="loop",depends=["loop"],options=[dict(id="x",token_cap=0)])],[],token_budget=50)
        self.steps[0]["options"][0]["token_cap"]=True
        with self.assertRaises(ValueError):
            self.r([])

    def test_overrun_holds_and_does_not_claim_verification(self):
        r=self.item("analyze","main","verified",31)
        self.assertEqual(self.r([r],30)["reason"],"total_spend_exceeded")
        self.assertNotIn("analyze",self.r([r],30)["finished"])

    def scope(self, **updates):
        r=fixture()
        r.update(execution_mode="auto",requirements_assessed=True,host_modes=["direct"],
                 host_tools=[],authorized_tools=[])
        r.update(updates)
        return r

    def test_resume_without_scope_cannot_downgrade(self):
        r=self.scope()
        receipt=plan(r)["policy_receipt"]
        history=[dict(candidate="bad",model_id="native-small",model_tier="basic",
                      execution_mode="direct",used_tools=[],gross_tokens=100)]
        self.assertEqual(recover_scoped(r,policy_receipt=receipt,history=history)["action"],"confirm_attempt")
        dropped=dict(r);dropped.pop("execution_mode")
        for changed in (dropped,dict(r,estimate=None),dict(r,continuation=True)):
            self.assertEqual(recover_scoped(changed,policy_receipt=receipt,history=history)["action"],"review")

    def test_confirmed_does_not_override_explicit_model_approval(self):
        self.assertEqual(plan(self.scope(approved_basic_model="other"))["action"],"defer")
        self.assertEqual(plan(self.scope(next_call_upper_bound=None))["action"],"defer")

    def test_verified_but_unmetered_result_is_not_release(self):
        r=self.scope()
        history=[dict(candidate="ok",model_id="native-small",model_tier="basic",
                      execution_mode="direct",used_tools=[],gross_tokens=None)]
        out=recover_scoped(r,policy_receipt=plan(r)["policy_receipt"],history=history)
        self.assertEqual(out["action"],"review")
        self.assertEqual(out["recovery"]["verification"]["status"],"pass")

    def test_cli_duplicate_fields_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/"request.json"
            p.write_text('{"execution_mode":"defer","execution_mode":"direct"}')
            r=subprocess.run([sys.executable,"-B",str(SCRIPTS/"adaptive_runtime.py"),"plan",str(p)],
                             capture_output=True,text=True,timeout=5)
            self.assertEqual(r.returncode,2)
            self.assertEqual(r.stdout,"")

