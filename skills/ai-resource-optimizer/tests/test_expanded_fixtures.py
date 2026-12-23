import json
from pathlib import Path
import sys
import unittest

PILOT=Path(__file__).resolve().parents[3]/'pilot'
sys.path.insert(0,str(PILOT))
from quality import raw_verdict


class ExpandedPublicFixtures(unittest.TestCase):
    def test_rubrics_are_explicit_and_deterministic(self):
        cases=json.loads((PILOT/'fixtures/expanded-public.json').read_text())
        self.assertEqual(len({c['id'] for c in cases}),len(cases))
        for c in cases:
            if c['scoring']=='objective':
                key=[{'kind':'exact','expected':c['expected']}]
                self.assertEqual(raw_verdict(json.dumps(c['expected']),key),'pass')
                self.assertNotEqual(raw_verdict(json.dumps(c['expected'])+' explanation',key),'pass')
            else:
                self.assertEqual(c['scoring'],'human')
                self.assertNotIn('expected',c)
                self.assertTrue(c['rubric'])
