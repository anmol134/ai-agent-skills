import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from case_intelligence import search

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'cases.jsonl'
        self.rows=[dict(id='a', title={'en':'Three.js train'}, what={'en':'camera render'}, stack=['threejs'], category='compare', shares=['prompt']),dict(id='b',title='ARM demo',what='native render',stack=['native'],category='engineering',shares=['recipe']),dict(id='c',title='Three.js scene',what='render scene',stack=['threejs'],category='3d',shares=['code'])]
        self.path.write_text('\n'.join(map(json.dumps,self.rows)),encoding='utf8')
    def test_match(self): self.assertEqual(search(self.path,'ARM')['cases'][0]['id'],'b')
    def test_no_match(self): self.assertEqual(search(self.path,'unrelated')['cases'],[])
    def test_category(self): self.assertEqual(search(self.path,'render',category='3d')['cases'][0]['id'],'c')
    def test_stack(self): self.assertEqual(len(search(self.path,'render',stack='threejs')['cases']),2)
    def test_shares(self): self.assertEqual(search(self.path,'render',shares='recipe')['cases'][0]['id'],'b')
    def test_limit(self): self.assertEqual(len(search(self.path,'render',limit=1)['cases']),1)
    def test_budget(self): self.assertLessEqual(len(json.dumps(search(self.path,'render',budget=400),ensure_ascii=False,separators=(',',':')).encode()),400)
    def test_bounds(self):
        with self.assertRaises(ValueError): search(self.path,'render',limit=9)
    def test_empty(self):
        with self.assertRaises(ValueError): search(self.path,' ')
    def test_oversize(self):
        self.path.write_bytes(b'x'*131073)
        with self.assertRaises(ValueError): search(self.path,'render')
    def test_trust(self): self.assertEqual(search(self.path,'ARM')['cases'][0]['evidence'],'unverified external reference')
    def test_determinism(self): self.assertEqual(search(self.path,'render'),search(self.path,'render'))
    def test_duplicate(self):
        self.path.write_text('\n'.join(map(json.dumps,[self.rows[0]]*3)))
        self.assertEqual(len(search(self.path,'train')['cases']),1)
    def test_unicode(self):
        self.path.write_text(json.dumps(dict(id='u',title='हिंदी कथा'),ensure_ascii=False),encoding='utf8')
        self.assertEqual(search(self.path,'कथा')['cases'][0]['id'],'u')

if __name__=='__main__': unittest.main()
