import unittest,tempfile,json,os,uuid
from pathlib import Path
from engine import Engine
from source_tools import system_sources,listing,preview,chrome_html,QUICK_ACCESS_FILE

class SourceTests(unittest.TestCase):
 def test_presets_and_html(self):
  with tempfile.TemporaryDirectory() as d:
   base=Path(d);local=base/'local';roaming=base/'roaming'
   profiles=local/'Google'/'Chrome'/'User Data'
   for name in ('Default','Profile 1'):
    p=profiles/name;p.mkdir(parents=True)
    (p/'Bookmarks').write_text(json.dumps({'roots':{'bookmark_bar':{'type':'folder','name':'A & B','children':[{'type':'url','name':'Example <test>','url':'https://example.com/?a=1&b=2'}]}}}),encoding='utf-8')
    (p/'Login Data').write_text('not included')
   qa=roaming/'Microsoft'/'Windows'/'Recent'/'AutomaticDestinations'/QUICK_ACCESS_FILE
   qa.parent.mkdir(parents=True);qa.write_bytes(b'quick-access-fixture')
   found=system_sources(local,roaming)
   self.assertEqual([x['kind'] for x in found],['chrome','chrome','quick_access'])
   self.assertFalse(any('Login Data' in x['path'] for x in found))
   content=chrome_html(profiles/'Default'/'Bookmarks')
   self.assertIn('Example &lt;test&gt;',content);self.assertIn('a=1&amp;b=2',content)
   self.assertIn('NETSCAPE-Bookmark-file-1',content)
 def test_scan_globs_tree_and_preview(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);source=root/'source';source.mkdir()
   (source/'keep.txt').write_bytes(b'123')
   (source/'drop.tmp').write_bytes(b'12345')
   (source/'build').mkdir();(source/'build'/'a.txt').write_bytes(b'1')
   (source/'sub').mkdir();(source/'sub'/'archive.txt').write_bytes(b'11')
   other=Engine(root/'data');s=other.settings()
   s['plans']=[{'id':'a'*32,'name':'existing','sources':[str(source)]}];other.save(s)
   plan={'id':'b'*32,'name':'preview','sources':[str(source),str(source/'keep.txt')],'exclude':['*.tmp','build','sub/archive.txt']}
   result=preview(other,plan)
   self.assertEqual(result['files'],1);self.assertEqual(result['bytes'],3)
   self.assertTrue(result['overlaps']);self.assertFalse(result['partial'])
   entries=listing(str(source))['items']
   self.assertEqual({x['name'] for x in entries},{'build','sub','keep.txt','drop.tmp'})
   self.assertEqual(listing(str(source),query='keep')['items'][0]['name'],'keep.txt')
   self.assertEqual([x[0].name for x in other.scan(plan)],['keep.txt'])
if __name__=='__main__':unittest.main()
