import copy
from pathlib import Path
import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'pilot'))
from boundary import admit_record, bound, read_json
from harness import Harness
import test_gated_score


class RecordBoundary(unittest.TestCase):
    def test_strict_import(self):
        with tempfile.TemporaryDirectory() as temp:
            f = Path(temp)/'file.json'
            for contents in ('{"status":"ok","status":"wrong"}','{"x":1e999}', '['*1000+'0'+']'*1000):
                f.write_text(contents)
                with self.subTest(), self.assertRaises(ValueError):
                    read_json(f)
            f.write_text('{"text":"नमस्ते"}', encoding='utf-8')
            self.assertEqual(read_json(f), {'text':'नमस्ते'})

    def test_bound_cycle_and_large_values(self):
        cycle=[]; cycle.append(cycle)
        for invalid in (cycle, 'é'*65537, 2**2000, {'x': float('inf')}, [0]*18001):
            with self.subTest(), self.assertRaises(ValueError):
                bound(invalid)

    def test_provider_metadata_drops_unrelated_fields(self):
        f=test_gated_score.GatedScore(); f.setUp()
        entry=copy.deepcopy(f.rows[0]['gateway'])
        attempt=entry['attempts'][0]
        attempt['headers'].update({'Authorization':'fake-credential','Set-Cookie':'fake-cookie',
                                   'X-Fallback-Detail':'sensitive arbitrary diagnostic'})
        attempt['raw_response']='fake-provider-body'
        result=admit_record({'status':'completed','gateway':entry})
        self.assertNotIn('fake-',str(result))
        self.assertNotIn('sensitive',str(result))
        self.assertEqual(result['gateway']['attempts'][0]['headers']['x-fallback-detail'],'present')

    def test_duplicate_header_is_unknown(self):
        f=test_gated_score.GatedScore(); f.setUp(); g=f.rows[0]['gateway']
        g['attempts'][0]['headers']['x-routed-via']='p/m'
        self.assertIsNone(admit_record({'gateway':g})['gateway'])

    def test_unsupported_executor_field(self):
        with self.assertRaises(ValueError):
            admit_record({'tool_permission':'grant'})

    def test_journal_regular_private_file(self):
        f=test_gated_score.GatedScore(); f.setUp()
        prompts=[{'task':'t','prompt':'Return ok'}]
        with tempfile.TemporaryDirectory() as temp:
            target=Path(temp)/'real.db'
            with Harness(target,f.key,f.plan,prompts,max_trials=3):
                if os.name!='nt':
                    self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o600)
            if os.name!='nt':
                link=Path(temp)/'link.db'; link.symlink_to(target)
                with self.assertRaisesRegex(ValueError,'regular file'):
                    Harness(link,f.key,f.plan,prompts,max_trials=3)
