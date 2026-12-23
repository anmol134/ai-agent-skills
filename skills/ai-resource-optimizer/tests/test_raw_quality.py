import json
from pathlib import Path
import sys
import tempfile
import unittest

PILOT = Path(__file__).resolve().parents[3] / 'pilot'
sys.path.insert(0, str(PILOT))
from gated_score import evaluate
from harness import Harness
from quality import raw_verdict
from score import score
import test_gated_score


class RawQuality(unittest.TestCase):
    key = json.loads((PILOT / 'answer-key.json').read_text())

    def test_all_public_goldens(self):
        outputs = {
            'm01': '43/60', 'm02': '2/3', 'm03': '1234567/7654321', 'm04': '367/880',
            'j01': '{"count":0,"id":"0042","active":false}',
            'j02': '["007","12","012","7"]', 'j03': '["D","B"]',
            'j04': '{"amount":"12.00","approved":true,"note":null}',
            'e01': '{"date":"2026-10-04","reference":"00018"}',
            'e02': '17', 'e03': '["alpha","gamma"]',
            'e04': '{"source_total":120,"verified_total":101}',
        }
        self.assertEqual(set(outputs), set(self.key))
        for task, raw in outputs.items():
            with self.subTest(task=task):
                self.assertEqual(raw_verdict(raw, self.key[task]), 'pass')

    def test_near_miss_per_task(self):
        outputs = {
            'm01': '86/120', 'm02': '0.6666666667', 'm03': '1234567/7654320', 'm04': '+367/880',
            'j01': '{"count":false,"id":"0042","active":false}',
            'j02': '["007","12","7","012"]', 'j03': '["B","D"]',
            'j04': '{"amount":"12.0","approved":true,"note":null}',
            'e01': '{"date":"2026-09-30","reference":"00018"}',
            'e02': '99', 'e03': '["alpha","gamma","delta"]',
            'e04': '{"source_total":101,"verified_total":101}',
        }
        self.assertEqual(set(outputs), set(self.key))
        for task, raw in outputs.items():
            with self.subTest(task=task):
                self.assertIn(raw_verdict(raw, self.key[task]), {'format_error', 'wrong_value'})

    def test_strict_json(self):
        invalid = ['```json\n17\n```', '17 extra', '17 17', '{"x":{"a":1,"a":1}}',
                   '{"n":NaN}', '[Infinity]', '1e999', '"\\ud800"', '0' * 514,
                   '[' * 65 + '17' + ']' * 65, '\ufeff17', '{"a":1,"\\u0061":1}']
        for raw in invalid:
            with self.subTest(raw=raw[:50]):
                self.assertEqual(raw_verdict(raw, self.key['e02']), 'format_error')

    def test_json_surrounding_whitespace_allowed(self):
        self.assertEqual(raw_verdict(' \r\n17\t', self.key['e02']), 'pass')

    def test_wrong_type_not_equal(self):
        for wrong in ('17.0', '"17"', 'true'):
            self.assertEqual(raw_verdict(wrong, self.key['e02']), 'wrong_value')

    def test_byte_and_type_limit(self):
        for bad in ('あ' * 22000, '0' * 65537, None, 17, '\ud800'):
            self.assertEqual(raw_verdict(bad, self.key['e02']), 'invalid_raw_output')

    def test_unsupported_not_passed(self):
        self.assertEqual(raw_verdict('ok', [{'kind':'literal', 'expected':'ok'}]), 'unsupported_rubric')

    def test_fraction_requires_canonical_format(self):
        for wrong in ('+2/3', '02/3', '4/6', '2/03', '2/-3', '2/0', '2 /3'):
            self.assertEqual(raw_verdict(wrong, self.key['m02']), 'format_error')

    def test_fraction_negative_and_integer(self):
        for raw, operands in (('-2/3', ['1/3','1']), ('0/1',['1','1']), ('2/1',['3','1'])):
            self.assertEqual(raw_verdict(raw, [{'kind':'arithmetic','operation':'subtract','operands':operands}]), 'pass')


class QualityIntegration(unittest.TestCase):
    def setUp(self):
        f = test_gated_score.GatedScore()
        f.setUp()
        self.key, self.plan, self.rows = f.key, f.plan, f.rows

    def test_legacy_split(self):
        groups = score(self.key, self.rows)['groups']
        self.assertTrue(all(g['legacy_passes'] == 1 and g['raw_trials'] == 0 for g in groups))
        self.assertTrue(all(g['trial_ids'] == [['t', 1]] for g in groups))

    def test_raw_wins_over_cleanup(self):
        self.rows[0]['raw_answer'] = 'Here is the answer: "ok"'
        g = score(self.key, self.rows)['groups'][0]
        self.assertEqual((g['passes'], g['raw_outcomes']), (0, {'format_error': 1}))

    def test_valid_raw_only(self):
        for r in self.rows:
            r['raw_answer'] = '"ok"'
            del r['answer']
        report = evaluate(self.key, self.plan, self.rows)
        self.assertTrue(all(g['raw_passes'] == 1 for g in report['clean_matched_descriptive']['groups']))

    def test_match_must_not_mix(self):
        self.rows[0]['raw_answer'] = '"ok"'
        report = evaluate(self.key, self.plan, self.rows)
        self.assertEqual(report['status'], 'schedule_not_clean')
        self.assertEqual(len(report['mixed_quality_blocks']), 1)
        self.assertEqual(report['observed_trials'], 3)

    def test_harness_retains_malformed_quality_as_completed(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'run.db'
            tasks = [{'task':'t','prompt':'Return only the JSON string "ok"'}]
            def executor(planned, prompt):
                self.assertEqual(prompt, tasks[0]['prompt'])
                raw = '"ok"' if planned['arm'] != 'B' else 'ok'
                r = next(r for r in self.rows if r['arm'] == planned['arm'])
                return {**{k: v for k, v in r.items() if k not in planned and k != 'answer'}, 'raw_answer': raw}
            with Harness(path, self.key, self.plan, tasks, max_trials=3) as harness:
                harness.run(executor, limit=2)
            with Harness(path, self.key, self.plan, tasks, max_trials=3) as harness:
                report = harness.run(executor, limit=1)
        self.assertEqual(report['records'][2]['status'], 'completed')
        g = report['evaluation']['clean_matched_descriptive']['groups'][2]
        self.assertEqual((g['passes'], g['raw_outcomes']), (0, {'format_error': 1}))

    def test_raw_pass_cannot_erase_workflow_failure(self):
        self.rows[0].update(raw_answer='"ok"', status='timeout')
        g = score(self.key, self.rows)['groups'][0]
        self.assertEqual((g['passes'], g['raw_outcomes']), (0, {'timeout': 1}))

    def test_raw_plan_never_falls_back(self):
        for planned in self.plan:
            planned['quality_mode'] = 'raw'
        report = evaluate(self.key, self.plan, self.rows)
        self.assertEqual(report['status'], 'schedule_not_clean')
        self.assertEqual(len(report['missing_raw_outputs']), 3)
        self.assertTrue(all(g['passes'] == 0 for g in report['all_observed_descriptive']['groups']))

    def test_plan_cannot_use_different_modes_by_arm(self):
        self.plan[0]['quality_mode'] = 'raw'
        with self.assertRaisesRegex(ValueError, 'mode must match'):
            evaluate(self.key, self.plan, self.rows)

    def test_raw_plan_accepts_real_format_failures(self):
        for planned, row in zip(self.plan, self.rows):
            planned['quality_mode'] = 'raw'
            row['raw_answer'] = 'ok'
        report = evaluate(self.key, self.plan, self.rows)
        self.assertEqual(report['status'], 'clean_schedule_complete')
        self.assertTrue(all(g['passes'] == 0 for g in report['clean_matched_descriptive']['groups']))
