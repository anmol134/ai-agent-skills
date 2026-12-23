import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from adaptive_runtime import plan,recover
from prompt_intelligence import digest,STAGES
from amplification import verify
from teacher_library import compile_strategy


def fixture():
    prompt='Compute result; preserve requested JSON format.'
    models=[dict(id='native-small',label='MiMo-V2.6-Flash Free',source='opencode_native',tier='economy',resource_rank=1,available=True,qualified=True,context_tokens=200000,tools=['files'],efforts=['low'],student_revision='small-r1'),
            dict(id='native-strong',label='Nemotron 3.5 Super VL',source='opencode_native',tier='advanced',resource_rank=3,available=True,qualified=True,context_tokens=1000000,tools=['files'],efforts=['high'])]
    return dict(prompt=prompt,original_sha256=digest(prompt),host='opencode',models=models,
                complexity='economy',risk='normal',prompt_mode=True,consent=True,model_confirmed=True,selected_model='native-small',needs_structure=True,
                checks=[dict(kind='exact',expected='ok')],estimate=dict(dict.fromkeys(STAGES,10),baseline=100),
                token_budget=1000,initial_overhead_tokens=20,next_call_upper_bound={'basic':200,'advanced':400},
                approved_basic_model='native-small',approved_advanced_model='native-strong',max_attempts=3)


class AdaptiveRuntimeTests(unittest.TestCase):
    def setUp(self): self.r=fixture()
    def action(self,**kw): return plan(dict(self.r,**kw))['action']
    def test_native_direct(self): self.assertEqual(self.action(prompt_mode=False,direct=True,models=[]),'direct')
    def test_high_risk(self): self.assertEqual(self.action(risk='high',prompt_mode=False,direct=True),'human_review')
    def test_unknown_risk(self): self.assertEqual(self.action(risk='unknown'),'human_review')
    def test_model_advice_before_consent(self): self.assertEqual(self.action(consent=None),'ask_consent')
    def test_continuation(self): self.assertEqual(self.action(consent=None,continuation=True),'native')
    def test_refusal(self): self.assertEqual(self.action(consent=False),'native')
    def test_wrong_revision(self): self.assertEqual(self.action(original_sha256='bad'),'review')
    def test_manual_confirmation(self): self.assertEqual(self.action(model_confirmed=False),'select_model')
    def test_wrong_selected_model(self): self.assertEqual(self.action(selected_model='native-strong'),'select_model')
    def test_amplification(self):
        out=plan(self.r);self.assertEqual(out['action'],'amplified');self.assertTrue(out['compilation']['prompt'].endswith(self.r['prompt']))
        self.assertFalse(out['provider_limit_enforced']);self.assertIsNone(out['allowance_savings'])
    def test_direct_optin(self): self.assertEqual(self.action(direct=True),'native')
    def test_unverifiable(self): self.assertEqual(self.action(checks=[]),'native')
    def test_literal_only(self): self.assertEqual(self.action(checks=[dict(kind='literal',expected='ok')]),'native')
    def test_negative_benefit(self): self.assertEqual(self.action(estimate=dict(dict.fromkeys(STAGES,10),baseline=1),experimental_trial=True),'native')
    def test_unknown_benefit(self): self.assertEqual(self.action(estimate=None),'native')
    def test_explicit_experiment(self): self.assertEqual(self.action(estimate=None,experimental_trial=True),'amplified')
    def test_unknown_meter(self): self.assertEqual(self.action(initial_overhead_tokens=None),'native_or_defer')
    def test_insufficient_budget(self): self.assertEqual(self.action(token_budget=100),'native_or_defer')
    def test_no_resource_no_scaffold(self): self.assertEqual(self.action(needs_structure=False),'native')
    def test_strong_bypass(self): self.assertEqual(self.action(complexity='advanced',selected_model='native-strong'),'native')
    def test_external_provider_filtered(self):
        m=copy.deepcopy(self.r['models'][0]);m['source']='external';self.assertEqual(self.action(models=[m]),'assess_or_defer')
    def test_unknown_label_filtered(self):
        m=copy.deepcopy(self.r['models'][0]);m['label']='Other';self.assertEqual(self.action(models=[m]),'assess_or_defer')
    def test_portable_other_host(self):
        m=copy.deepcopy(self.r['models'][0]);m['source']='other';self.assertEqual(self.action(host='other',models=[m]),'amplified')
    def test_local_job(self):
        out=plan(dict(self.r,local_job=dict(operation='add',operands=['0.1','0.2']),local_authorized=True,checks=[]));self.assertEqual(out['value'],'3/10');self.assertEqual(out['action'],'local_result')
    def test_local_no_authorization(self): self.assertEqual(self.action(local_job={'operation':'arbitrary'},local_authorized=False),'amplified')
    def test_local_consent(self): self.assertEqual(self.action(consent=None,local_job=dict(operation='add',operands=['1','2']),local_authorized=True),'ask_consent')
    def test_skill_requires_review(self):
        row=dict(id='compute',description='compute result',reviewed=True,compatible=True,path='skills/compute/SKILL.md',sha256='a'*64,bytes=100)
        self.assertEqual(self.action(skill_catalog=[row]),'review_skill')
    def test_teacher_priority(self):
        p=dict(id='one',revision='1',family='calc',student='small-r1',teacher='teacher',strategy='Use exact arithmetic.',source_revision='trace',expires='2027-01-01')
        from teacher_library import digest as d
        h=d(p);e=dict(artifact_sha256=h,student='small-r1',basis='provider_reported',complete=True,sealed_split=True,matched_conditions=True,runtime_advanced=False,train_ids=['t'],heldout=[dict(id=str(i),baseline_pass=True,candidate_pass=True,critical_pass=True,baseline_tokens=100,candidate_tokens=50) for i in range(5)],offline_tokens=0,expected_reuses=5)
        v=compile_strategy(p,e,dict(artifact_sha256=h,approved=True,independent=True,security_reviewed=True,reviewer='reviewer',evidence_id='e'),'2026-12-15')
        out=plan(dict(self.r,family='calc',library=dict(artifacts=[v['artifact']],trusted_digests=[v['registry_sha256']],today='2026-12-15')))
        self.assertEqual(out['resource']['kind'],'teacher_strategy')
    def history(self,answer='bad',**kw): return [dict(dict(candidate=answer,gross_tokens=200,model_id='native-small',model_tier='basic'),**kw)]
    def test_verified_pass(self): self.assertEqual(recover(dict(self.r,history=self.history('ok')))['action'],'deliver')
    def test_retry(self): self.assertEqual(recover(dict(self.r,history=self.history()))['model'],'native-small')
    def test_explicit_escalation(self): self.assertEqual(recover(dict(self.r,history=self.history(),allow_advanced=True))['model'],'native-strong')
    def test_no_unapproved_escalation(self): self.assertEqual(recover(dict(self.r,history=self.history(),allow_advanced=True,approved_advanced_model='unknown'))['model'],'native-small')
    def test_unknown_attempt_model(self): self.assertEqual(recover(dict(self.r,history=self.history(model_id='unknown')))['action'],'review')
    def test_tier_mismatch(self): self.assertEqual(recover(dict(self.r,history=self.history(model_tier='advanced')))['action'],'review')
    def test_no_approved_retry(self): self.assertEqual(recover(dict(self.r,history=self.history(),approved_basic_model='unknown'))['action'],'stop')
    def test_unknown_attempt_usage(self): self.assertEqual(recover(dict(self.r,history=self.history(gross_tokens=None)))['action'],'stop')
    def test_local_wrong_check(self): self.assertEqual(self.action(local_job=dict(operation='add',operands=['1','2']),local_authorized=True),'review')
    def test_duplicate_profile(self):
        with self.assertRaises(ValueError):self.action(models=self.r['models']+[self.r['models'][0]])
    def test_recover_low_risk(self): self.assertEqual(recover(dict(self.r,risk='low',history=self.history()))['action'],'confirm_attempt')
    def test_recover_high_risk(self): self.assertEqual(recover(dict(self.r,risk='high',history=self.history('ok')))['action'],'human_review')
    def test_recover_no_verifier(self): self.assertEqual(recover(dict(self.r,checks=[]))['action'],'review')
    def test_nested_bool_not_int(self): self.assertEqual(verify({'a':True},[dict(kind='exact',expected={'a':1})])['status'],'fail')
    def explicit(self, **kw):
        return dict(dict(self.r, execution_mode='auto', requirements_assessed=True, host_modes=['local','direct','minimal','selective_tools','full_agent'], host_tools=['files'], authorized_tools=['files']), **kw)
    def test_execution_mode_direct(self):
        out=plan(self.explicit(execution_mode='direct',prompt_mode=False));self.assertEqual(out['action'],'native');self.assertEqual(out['execution_mode'],'direct');self.assertTrue(out['inference_accounting_required'])
    def test_execution_mode_local(self):
        out=plan(self.explicit(execution_mode='local',local_job=dict(operation='add',operands=['1','2']),local_authorized=True,checks=[]));self.assertEqual(out['action'],'local_result');self.assertEqual(out['value'],'3')
    def test_execution_mode_local_requires_authorized_job(self):
        self.assertEqual(plan(self.explicit(execution_mode='local'))['action'],'defer')
    def test_execution_mode_invalid(self):
        for mode in ('unsafe','native','amplified'):
            with self.assertRaises(ValueError):self.action(execution_mode=mode)
    def test_execution_mode_preserves_risk_gate(self):
        self.assertEqual(plan(self.explicit(risk='high'))['action'],'human_review')
    def test_required_tool_matches_model(self):
        out=plan(dict(self.r,tools=['files'],authorized_tools=['files']));self.assertEqual(out['action'],'amplified')
    def test_missing_authorization(self):
        self.assertEqual(self.action(tools=['files']),'review')
        self.assertEqual(plan(self.explicit(tools=['files'],authorized_tools=None))['action'],'defer')
    def test_auto_modes(self):
        for kwargs, mode in [({},'direct'),({'needs_agent_context':True},'minimal'),({'required_tools':['files']},'selective_tools'),({'needs_full_agent':True,'full_agent_authorized':True},'full_agent')]:
            out=plan(self.explicit(**kwargs));self.assertEqual(out['execution_mode'],mode);self.assertEqual(out['action'],'amplified')
    def test_direct_cannot_drop_tools(self):
        self.assertEqual(plan(self.explicit(execution_mode='direct',required_tools=['files']))['action'],'defer')
        self.assertEqual(self.action(direct=True,prompt_mode=False,required_tools=['files']),'review')
    def test_no_mode_escalation(self):
        self.assertEqual(plan(self.explicit(needs_agent_context=True,host_modes=['full_agent']))['action'],'defer')
    def test_full_agent_permission(self):
        self.assertEqual(plan(self.explicit(needs_full_agent=True))['action'],'defer')
    def test_host_unknown(self):
        self.assertEqual(plan(self.explicit(host_modes=[]))['action'],'defer')
        self.assertEqual(plan(self.explicit(required_tools=['files'],host_tools=[]))['action'],'defer')
    def test_direct_budget_and_confirmation(self):
        self.assertEqual(plan(self.explicit(execution_mode='direct',token_budget=10))['action'],'defer')
        self.assertEqual(plan(self.explicit(execution_mode='direct',model_confirmed=False))['action'],'select_model')
        self.assertEqual(plan(self.explicit(execution_mode='direct',consent=None))['action'],'ask_consent')
    def test_explicit_defer(self):
        self.assertEqual(plan(self.explicit(execution_mode='defer'))['action'],'defer')
    def test_recovery_policy(self):
        r=self.explicit(required_tools=['files']);out=plan(r)
        r.update(policy_receipt=out['policy_receipt'],history=self.history(execution_mode='selective_tools',used_tools=['files']))
        self.assertEqual(recover(r)['action'],'confirm_attempt')
        for change in ({'authorized_tools':[]},{'execution_mode':'full_agent'},{'token_budget':2000},{'policy_receipt':'bad'},{'history':self.history(execution_mode='full_agent',used_tools=['files'])},{'history':self.history(execution_mode='selective_tools',used_tools=['shell'])}):
            self.assertEqual(recover(dict(r,**change))['action'],'review')
    def test_conflicting_permission_aliases(self):
        self.assertEqual(plan(self.explicit(tools=['files'],allowed_tools=[]))['action'],'defer')
    def test_recovery_receipt_and_model(self):
        r=self.explicit();out=plan(r)
        r.update(policy_receipt=out['policy_receipt'],history=self.history(execution_mode='direct',used_tools=[]))
        self.assertEqual(recover(r)['action'],'confirm_attempt')
        self.assertEqual(recover(dict(r,execution_mode=None))['action'],'review')
        self.assertEqual(recover(dict(r,history=[]))['action'],'review')
        self.assertEqual(recover(dict(r,history=self.history(execution_mode='direct',used_tools=[],model_id='native-strong',model_tier='advanced')))['action'],'review')
        models=copy.deepcopy(r['models']);models[0]['student_revision']='changed'
        self.assertEqual(recover(dict(r,models=models))['action'],'review')
    def test_auto_local_and_no_inference(self):
        out=plan(self.explicit(local_job=dict(operation='add',operands=['1','2']),local_authorized=True,checks=[],models=[],token_budget=0))
        self.assertEqual(out['action'],'local_result');self.assertEqual(out['execution_mode'],'local')
    def test_direct_native_budget_unknown(self):
        self.assertEqual(plan(self.explicit(prompt_mode=False,initial_overhead_tokens=None))['action'],'defer')
    def test_unassessed_requirements(self):
        out=plan(self.explicit(requirements_assessed=False));self.assertEqual(out['action'],'defer');self.assertNotIn('tool_allowlist',out)
    def test_denial_does_not_issue_allowlist(self):
        out=plan(self.explicit(required_tools=['files'],authorized_tools=[]));self.assertEqual(out['action'],'defer');self.assertNotIn('tool_allowlist',out)
    def test_skill_permission_separate(self):
        self.assertEqual(plan(self.explicit(skill_capabilities=['video']))['action'],'defer')
        self.assertEqual(plan(self.explicit(skill_capabilities=['video'],authorized_skill_capabilities=['video']))['action'],'review')
    def test_tool_authorization_denied_by_allowlist(self):
        out=plan(dict(self.r,tools=['files'],authorized_tools=[]))
        self.assertEqual(out['action'],'review');self.assertIn('tool authorization denied',out['reason'])
    def test_tool_authorization_never_drops_required_capability(self):
        out=plan(dict(self.r,tools=['files'],required_tools=['shell'],authorized_tools=['files','shell']))
        self.assertIn(out['action'],('review','assess_or_defer'))
    def test_tool_authorization_model_missing_capability(self):
        models=copy.deepcopy(self.r['models']);models[0]['tools']=[]
        self.assertEqual(self.action(models=models,required_capabilities=['files']),'review')
    def test_tool_authorization_malformed(self):
        with self.assertRaises(ValueError):self.action(tools='files')
        with self.assertRaises(ValueError):self.action(authorized_tools=[''])
    def test_recover_tool_authorization_fail_closed(self):
        out=recover(dict(self.r,history=self.history(),required_tools=['shell']))
        self.assertEqual(out['action'],'review');self.assertIn('shell',out['reason'])
    def test_recover_authorized_tools(self):
        out=recover(dict(self.r,history=self.history(),tools=['files'],authorized_tools=['files']))
        self.assertEqual(out['action'],'confirm_attempt')

if __name__=='__main__': unittest.main()
