import copy, tempfile, unittest
from pathlib import Path
from smart_planner import recommend
from engine import MB
class SmartPlannerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.base=Path(self.tmp.name)
        self.doc=self.base/'Documents';self.doc.mkdir()
        self.work=self.base/'Projects';self.work.mkdir()
        self.chrome=self.base/'Bookmarks';self.chrome.touch()
        self.quick=self.base/'QuickAccess';self.quick.touch()
        self.download=self.base/'Downloads';self.download.mkdir()
        self.ssh=self.base/'.ssh';self.ssh.mkdir()
        self.root=self.base/'LocalData';self.root.mkdir()
        self.items=[
            {'label':'文件','path':str(self.doc)},
            {'label':'文件（重新導向）','path':str(self.doc)},
            {'label':'D 槽 Projects','path':str(self.work)},
            {'label':'Chrome 書籤 · Default','kind':'chrome','path':str(self.chrome)},
            {'label':'Quick Access','kind':'quick_access','path':str(self.quick)},
            {'label':'下載','path':str(self.download)},
            {'label':'SSH 設定（敏感，需確認）','path':str(self.ssh)},
            {'label':'文件','path':str(self.root)}
        ]
        self.settings={'plans':[],'role':'sender','share':''}
        self.stats={'root':str(self.root),'free':4_000*MB,'packages':[]}
    def tearDown(self):self.tmp.cleanup()
    def group(self,mode='emergency'):
        return {g['key']:g for g in recommend(self.settings,self.stats,self.items,mode)['groups']}
    def test_safe_defaults_and_modes(self):
        orig=copy.deepcopy(self.settings)
        g=self.group()
        self.assertEqual(len(g['documents']['sources']),1)
        self.assertTrue(g['documents']['sources'][0]['selected'])
        self.assertTrue(g['projects']['sources'][0]['selected'])
        self.assertFalse(g['browser']['sources'][0]['selected'])
        self.assertFalse(g['quick']['sources'][0]['selected'])
        self.assertFalse(g['downloads']['sources'][0]['selected'])
        self.assertNotIn(str(self.ssh),str(g))
        self.assertNotIn(str(self.root),str(g))
        self.assertTrue(self.group('migration')['downloads']['sources'][0]['selected'])
        self.assertEqual(self.group('routine')['documents']['recommended_frequency'],'daily')
        self.assertEqual(self.settings,orig)
    def test_existing_plan_coverage_and_remaining_budget(self):
        self.settings['plans']=[{'id':'p','name':'Existing','sources':[str(self.doc)],'limit_mb':500}]
        self.stats['packages']=[{'plan':'p','size':100*MB,'status':'ready'}]
        out=recommend(self.settings,self.stats,self.items)
        docs=next(g for g in out['groups'] if g['key']=='documents')
        self.assertEqual(docs['sources'][0]['covered_by'],['Existing'])
        self.assertFalse(docs['sources'][0]['selected'])
        self.assertEqual(out['budget_mb'],3200)
        self.stats['free']=100*MB
        self.assertEqual(recommend(self.settings,self.stats,self.items)['budget_mb'],0)
    def test_no_discovered_and_invalid_mode(self):
        self.assertEqual(recommend(self.settings,self.stats,[])['groups'],[])
        with self.assertRaises(ValueError):recommend(self.settings,self.stats,self.items,'unknown')
if __name__=='__main__':unittest.main()
