import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import prompt_intelligence as pi


def model(mid, tier, rank, **kwargs):
    result = dict(id=mid, tier=tier, resource_rank=rank, available=True, qualified=True,
                  context_tokens=20000, tools=['files'], efforts=['low', 'medium', 'high'])
    result.update(kwargs)
    return result


def request(**kw):
    r = dict(prompt='Fix Café.py; do not change API v2.1. Budget ₹500.',
             complexity='standard', risk='normal', task_type='coding',
             models=[model('small','economy',1), model('mid','standard',2), model('large','advanced',3)],
             required_tools=['files'], context_tokens=5000)
    r.update(kw)
    r.setdefault('original_sha256', pi.digest(r['prompt']))
    return r


def stage_usage(n=0):
    return {s: dict(input_tokens=n, output_tokens=0, cached_input_tokens=0,
                    reasoning_output_tokens=0, model_requests=0, user_interventions=0,
                    compaction_tokens=0) for s in pi.STAGES}


class PromptIntelligenceTests(unittest.TestCase):
    def test_minimum_qualified_execution_and_separate_engineer(self):
        a = pi.advise(request(complexity='economy', engineering_complexity='advanced'))
        self.assertEqual(a['execution']['model'], 'small')
        self.assertEqual(a['engineering']['model'], 'large')
        self.assertTrue(a['consent_required'])

    def test_high_risk_requires_advanced(self):
        self.assertEqual(pi.advise(request(risk='high'))['execution']['model'], 'large')

    def test_unavailable_tools_and_context(self):
        self.assertIsNone(pi.choice(request(required_tools=['browser'])))
        self.assertIsNone(pi.choice(request(context_tokens=20001)))
        self.assertIsNone(pi.choice(request(models=[model('x','advanced',1,available=False)])))

    def test_unknown_does_not_invent_model(self):
        self.assertIsNone(pi.choice(request(models=[])))
        self.assertIsNone(pi.choice(request(risk='unknown')))

    def test_no_consent_no_compile(self):
        with self.assertRaises(ValueError):
            pi.compile_prompt(request())

    def test_decline_keeps_exact_original(self):
        r = request(consent=False, needs_structure=True, selected_model='mid', model_confirmed=True)
        out = pi.compile_prompt(r)
        self.assertEqual(out['prompt'], r['prompt'])
        self.assertTrue(out['execution_ready'])

    def test_model_confirmation_required(self):
        self.assertFalse(pi.compile_prompt(request(consent=True))['execution_ready'])
        self.assertFalse(pi.compile_prompt(request(consent=True, selected_model='small', model_confirmed=True))['execution_ready'])

    def test_revision_guard(self):
        with self.assertRaises(ValueError):
            pi.compile_prompt(request(consent=True, original_sha256='wrong'))

    def test_complete_estimate_and_negative_gate(self):
        costs = dict.fromkeys(pi.STAGES, 10)
        costs['baseline'] = 50
        r = request(consent=True, needs_structure=True, estimate=costs)
        self.assertEqual(pi.estimate(r)['net_tokens'], -20)
        self.assertEqual(pi.compile_prompt(r)['prompt'], r['prompt'])
        costs['baseline'] = 100
        self.assertEqual(pi.estimate(r)['net_tokens'], 30)

    def test_cost_override_requires_explicit_reason(self):
        costs = dict.fromkeys(pi.STAGES, 10)
        costs['baseline'] = 50
        r = request(consent=True, needs_structure=True, estimate=costs, quality_override=True)
        self.assertEqual(pi.compile_prompt(r)['prompt'], r['prompt'])
        r['quality_override_reason'] = 'User accepted additional cost for correctness'
        self.assertTrue(pi.compile_prompt(r)['engineered'])

    def test_pending_rewrite_requires_review_or_fallback(self):
        r = request(consent=True, selected_model='mid', model_confirmed=True, candidate_prompt='Fix file.')
        self.assertFalse(pi.compile_prompt(r)['execution_ready'])
        r['accept_fallback'] = True
        self.assertTrue(pi.compile_prompt(r)['execution_ready'])

    def test_incomplete_estimate_unknown(self):
        self.assertEqual(pi.estimate(request(estimate={'baseline': 100}))['decision'], 'unknown')

    def test_simple_task_unchanged(self):
        r = request(consent=True, complexity='economy')
        self.assertEqual(pi.compile_prompt(r)['prompt'], r['prompt'])

    def test_scaffold_preserves_original(self):
        r = request(consent=True, needs_structure=True)
        self.assertTrue(pi.compile_prompt(r)['prompt'].endswith(r['prompt']))

    def test_unicode_byte_budget(self):
        r = request(consent=True, needs_structure=True, max_prompt_bytes=1, selected_model='mid', model_confirmed=True)
        out = pi.compile_prompt(r)
        self.assertIsNone(out['prompt'])
        self.assertTrue(out['original_preserved_in_request'])
        self.assertFalse(out['within_budget'])
        self.assertFalse(out['execution_ready'])

    def test_literal_guard_rejects_omission(self):
        r = request(consent=True, candidate_prompt='Fix Café.py.', protected_literals=['₹500','do not change API v2.1'])
        self.assertEqual(pi.compile_prompt(r)['replacement_review']['status'], 'rejected')

    def test_literal_guard_is_not_semantic_review(self):
        r = request(consent=True, candidate_prompt='Fix Café.py; do not change API v2.1. Budget ₹500. Delete unrelated files.',
                    protected_literals=['₹500','do not change API v2.1'])
        out = pi.compile_prompt(r)
        self.assertEqual(out['replacement_review']['status'], 'review_required')
        self.assertEqual(out['prompt'], r['prompt'])

    def test_review_hash_binding(self):
        candidate = 'Fix Café.py. Budget ₹500; do not change API v2.1.'
        r = request(consent=True, candidate_prompt=candidate, protected_literals=['₹500','do not change API v2.1'],
                    semantic_review_passed=True, reviewed_candidate_sha256='wrong')
        self.assertEqual(pi.compile_prompt(r)['prompt'], r['prompt'])
        r['reviewed_candidate_sha256'] = pi.digest(candidate)
        self.assertEqual(pi.compile_prompt(r)['prompt'], candidate)

    def test_refusal_ignores_candidate(self):
        r = request(consent=False, candidate_prompt='New prompt')
        self.assertIsNone(pi.compile_prompt(r)['replacement_review'])

    def test_complete_cost_accounting(self):
        a, b = stage_usage(100), stage_usage(60)
        b['engineering']['input_tokens'] += 70
        b['engineering']['cached_input_tokens'] = 50
        b['execution']['output_tokens'] = 10
        b['execution']['reasoning_output_tokens'] = 5
        b['execution']['compaction_tokens'] = 3
        out = pi.compare(dict(baseline=a, candidate=b, comparable=True, quality_preserved=True, complete_accounting=True))
        self.assertEqual(out['candidate']['gross_tokens'], 500)
        self.assertEqual(out['candidate']['uncached_input_tokens'], 440)
        self.assertAlmostEqual(out['comparable_net_savings_percent'], 28.571)
        self.assertIsNone(out['allowance_savings_percentage_points'])

    def test_unknown_not_zero(self):
        a = stage_usage(100)
        a['engineering']['input_tokens'] = None
        self.assertIsNone(pi.workflow_usage(a)['gross_tokens'])
        with self.assertRaises(ValueError):
            pi.workflow_usage({'execution': {}})

    def test_incomplete_or_incomparable_no_claim(self):
        args = dict(baseline=stage_usage(100), candidate=stage_usage(1), comparable=True, quality_preserved=True)
        self.assertIsNone(pi.compare(args)['comparable_net_savings_percent'])
        args.update(complete_accounting=True, quality_preserved=False)
        self.assertEqual(pi.compare(args)['decision'], 'quality_regression')

    def test_invalid_subsets(self):
        a = stage_usage(1)
        a['execution']['cached_input_tokens'] = 2
        with self.assertRaises(ValueError):
            pi.workflow_usage(a)

    def test_allowance_same_window_only(self):
        base = dict(scope='fixture', limit_id='test', window='5h', reset_at='later', used_percent=10)
        obs = dict(isolated=True, before=base, after=dict(base, used_percent=12))
        self.assertEqual(pi.allowance_delta(obs)['percentage_points'], 2)
        obs['after']['reset_at'] = 'different'
        self.assertIsNone(pi.allowance_delta(obs))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / 'request.json'
            f.write_text(json.dumps(request()), encoding='utf-8')
            result = subprocess.run([sys.executable, '-B', str(SCRIPTS/'prompt_intelligence.py'), 'advise', str(f)],
                                    capture_output=True, text=True, encoding='utf-8', check=True)
            self.assertEqual(json.loads(result.stdout)['execution']['model'], 'mid')


if __name__ == '__main__':
    unittest.main()
