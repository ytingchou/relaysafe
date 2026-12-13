import unittest,tempfile,os,zipfile,json,time
from pathlib import Path
from engine import Engine,MB
from migration_audit import sender_report,receiver_report,find_uncovered
from migration_tools import adaptive_batch,mapped_path,validate_mappings,rescue_order,power_status
class MigrationTests(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    self.src=self.root/'source';self.src.mkdir()
    self.share=self.root/'share';self.share.mkdir()
    self.old=Engine(self.root/'old');self.new=Engine(self.root/'new')
    self.plan=lambda i,src:{'id':i*32,'name':'plan-'+i,'sources':[str(src)],'limit_mb':100,'priority':1,'frequency':'manual','skip_cache':True}
    for e in (self.old,self.new):
        s=e.settings();s.update(share=str(self.share),network_only=False);e.save(s)
    self.dest=Path(self.new.settings()['destination'])
 def tearDown(self):self.tmp.cleanup()
 def send(self,plan):
    self.old.backup(plan);self.old.transport();self.new.receive();self.old.transport()
 def test_integrity_report_and_mapping(self):
    (self.src/'a.txt').write_bytes(b'hello')
    p=self.plan('a',self.src);s=self.old.settings();s['plans']=[p];self.old.save(s)
    s=self.new.settings();s['restore_mappings']=[{'from':str(self.src),'to':'Projects/Work'}];self.new.save(s)
    self.assertEqual(sender_report(self.old,p)['summary']['not_backed_up']['files'],1)
    self.send(p)
    report=sender_report(self.old,p);self.assertEqual(report['summary']['acknowledged']['files'],1)
    f=self.src/'a.txt';st=f.stat();f.write_bytes(b'world');os.utime(f,ns=(st.st_atime_ns,st.st_mtime_ns))
    self.assertEqual(sender_report(self.old,p)['summary']['source_changed']['files'],1)
    f.write_bytes(b'hello');os.utime(f,ns=(st.st_atime_ns,st.st_mtime_ns))
    target=self.dest/'Projects'/'Work'/'a.txt';self.assertEqual(target.read_bytes(),b'hello')
    self.assertEqual(receiver_report(self.new)['summary']['verified']['files'],1)
    target.write_bytes(b'world')
    self.assertEqual(receiver_report(self.new)['summary']['mismatch']['files'],1)
    (self.src/'new.txt').write_text('new')
    p['exclude']=['new.txt'];s=self.old.settings();s['plans']=[p];self.old.save(s)
    self.assertEqual([Path(x['path']).name for x in find_uncovered(self.old,self.src)['items']],['new.txt'])
 def test_cross_plan_dedup_and_missing_reference_fallback(self):
    data=os.urandom(3*MB);first=self.src/'first.bin';first.write_bytes(data)
    a=self.plan('a',first);self.send(a)
    second=self.src/'second.bin';second.write_bytes(data);b=self.plan('b',second)
    self.old.backup(b);self.old.transport()
    package=next((self.share/'RelaySafe-v1').glob('*.relay'))
    with zipfile.ZipFile(package) as z:
        m=json.loads(z.read('manifest.json'));self.assertEqual(m['format'],2);self.assertTrue(m['entries'][0]['ref'])
    self.assertLess(package.stat().st_size,MB)
    self.new.receive();self.old.transport();self.assertEqual(next(self.dest.rglob('second.bin')).read_bytes(),data)
    # The next receive has no usable prior copy: a negative receipt causes full fallback.
    for name in ('first.bin','second.bin'):next(self.dest.rglob(name)).unlink()
    third=self.src/'third.bin';third.write_bytes(data);c=self.plan('c',third)
    self.old.backup(c);self.old.transport();self.new.receive()
    self.assertTrue(list((self.share/'RelaySafe-v1').glob('*.nack')))
    self.old.transport()
    with zipfile.ZipFile(next((self.share/'RelaySafe-v1').glob('*.relay'))) as z:
        self.assertEqual(json.loads(z.read('manifest.json'))['format'],1)
    self.new.receive();self.old.transport();self.assertEqual(next(self.dest.rglob('third.bin')).read_bytes(),data)
    self.assertEqual(sender_report(self.old,c)['summary']['acknowledged']['files'],1)
 def test_helpers(self):
    self.assertLess(adaptive_batch(300*MB,100000),adaptive_batch(300*MB,5*MB))
    self.assertEqual(mapped_path(r'D:\Work\proj\file.txt',[{'from':r'D:\Work','to':'Mapped'}]),['Mapped','proj','file.txt'])
    with self.assertRaises(ValueError):validate_mappings([{'from':r'D:\Work','to':'../escape'}])
    (self.src/'video.mp4').write_bytes(b'1');(self.src/'report.docx').write_bytes(b'2')
    self.assertEqual(next(rescue_order(self.old.scan(self.plan('a',self.src))))[0].name,'report.docx')
    self.assertIn('low',power_status())
if __name__=='__main__':unittest.main()
