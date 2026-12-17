import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from selective_runtime import select, preview, compare, wire

class TestRuntime(unittest.TestCase):
    def entry(self, **kw):
        return dict(dict(id='render', description='render video',path='render/SKILL.md',sha256='a'*64,bytes=900,reviewed=True,compatible=True,capabilities=['video']),**kw)
    def trial(self, **kw):
        from prompt_intelligence import STAGES, METRICS
        row=dict(dict(input_tokens=100,output_tokens=20,cached_input_tokens=0),**{k:v for k,v in kw.items() if k in METRICS})
        stages={stage:{k:0 for k in METRICS} for stage in STAGES}
        stages['execution'].update(row)
        return dict(dict(task='t1',model='m1',environment='e1',cache_regime='cold',measurement_basis='provider_reported',complete=True,quality_pass=True,stages=stages),**{k:v for k,v in kw.items() if k not in METRICS})
    def test_direct(self): self.assertEqual(select('video',[self.entry()],direct=True)['action'],'direct')
    def test_match(self): self.assertEqual(select('video',[self.entry()])['selected']['id'],'render')
    def test_review(self): self.assertIsNone(select('video',[self.entry(reviewed=False)])['selected'])
    def test_compat(self): self.assertIsNone(select('video',[self.entry(compatible=False)])['selected'])
    def test_required(self): self.assertIsNone(select('video',[self.entry()],required=['audio'])['selected'])
    def test_traversal(self): self.assertIsNone(select('video',[self.entry(path='../SKILL.md')])['selected'])
    def test_sha(self): self.assertIsNone(select('video',[self.entry(sha256='bad')])['selected'])
    def test_ambiguous(self): self.assertEqual(select('video',[self.entry(),self.entry(id='other')])['action'],'ambiguous')
    def test_no_match(self): self.assertIsNone(select('tax',[self.entry()])['selected'])
    def test_smaller(self): self.assertEqual(select('video',[self.entry(),self.entry(id='small',bytes=400)])['selected']['id'],'small')
    def test_bound(self): self.assertLessEqual(len(wire(select('video',[self.entry()],budget=256))),256)
    def test_preview(self):
        r=preview(b'abcdefghij',4); self.assertEqual(r['omitted_range'],[2,8]); self.assertEqual(bytes.fromhex(r['head_hex']+r['tail_hex']),b'abij')
    def test_short(self): self.assertEqual(preview(b'abc',10)['omitted_bytes'],0)
    def test_zero(self): self.assertEqual(preview(b'abc',0)['omitted_bytes'],3)
    def test_compare(self): self.assertEqual(compare(self.trial(),self.trial(input_tokens=80))['gross_token_delta'],20)
    def test_more(self): self.assertEqual(compare(self.trial(),self.trial(input_tokens=110))['decision'],'no_reduction')
    def test_quality(self): self.assertEqual(compare(self.trial(),self.trial(quality_pass=False))['decision'],'incomplete_or_quality_failure')
    def test_cache(self): self.assertEqual(compare(self.trial(),self.trial(cache_regime='warm'))['decision'],'incomparable')
    def test_unknown(self): self.assertEqual(compare(self.trial(),self.trial(cached_input_tokens=200))['decision'],'unknown_usage')
    def test_allowance(self): self.assertIsNone(compare(self.trial(),self.trial())['allowance_savings'])
    def test_estimate(self): self.assertEqual(compare(self.trial(measurement_basis='estimate'),self.trial(measurement_basis='estimate'))['decision'],'unverified_measurement')
