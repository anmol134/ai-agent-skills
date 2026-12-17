import unittest,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from skill_discovery import plan,screen

def row(**kw):
    return dict({'repo':'example/repo','path':'skills/prompt/SKILL.md','description':'prompt optimization evaluation','commit':'a'*40},**kw)
class Discovery(unittest.TestCase):
    def test_direct(self): self.assertFalse(plan('prompt',False)['searches'])
    def test_reuse(self): self.assertFalse(plan('prompt',True,True)['searches'])
    def test_sources(self): self.assertEqual(len(plan('prompt',True)['searches']),4)
    def test_empty(self): self.assertRaises(ValueError,plan,' ',True)
    def test_match(self): self.assertEqual(len(screen('prompt',[row()])['candidates']),1)
    def test_irrelevant(self): self.assertFalse(screen('astronomy',[row()])['candidates'])
    def test_duplicate(self): self.assertEqual(len(screen('prompt',[row(),row(repo='EXAMPLE/repo')])['candidates']),1)
    def test_path_traversal(self): self.assertFalse(screen('prompt',[row(path='../SKILL.md')])['candidates'])
    def test_invalid_repo(self): self.assertFalse(screen('prompt',[row(repo='https://evil.com')])['candidates'])
    def test_unpinned(self): self.assertIn('pinned_commit',screen('prompt',[row(commit='main')])['candidates'][0]['missing'])
    def test_no_install(self): self.assertFalse(screen('prompt',[row()])['install_authorized'])
    def test_attestation(self):
        r=row(license='MIT',**{k:True for k in ('source_reviewed','license_reviewed','security_reviewed','compatibility_tested','net_benefit_tested')})
        self.assertEqual(screen('prompt',[r])['candidates'][0]['status'],'review_attested')
        self.assertFalse(screen('prompt',[r])['install_authorized'])
    def test_budget(self): self.assertLessEqual(len(json.dumps(screen('prompt',[row(description='prompt '*300)],budget=256),ensure_ascii=False,separators=(',',':')).encode()),256)
    def test_ranking(self): self.assertEqual(screen('prompt optimization',[row(repo='x/y',description='prompt'),row()])['candidates'][0]['repo'],'example/repo')
    def test_limit(self): self.assertEqual(len(screen('prompt',[row(repo=f'a/b{i}') for i in range(10)],limit=2)['candidates']),2)
    def test_bad_bounds(self): self.assertRaises(ValueError,screen,'prompt',[],limit=0)
if __name__=='__main__': unittest.main()
