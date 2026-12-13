import unittest,tempfile,os,uuid,shutil
from pathlib import Path
import engine
from engine import Engine,MB
class RelayTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
  self.src=self.root/'source'; self.src.mkdir(); self.share=self.root/'share'; self.share.mkdir()
  self.old=Engine(self.root/'old'); self.new=Engine(self.root/'new')
  self.plan={'id':uuid.uuid4().hex,'name':'緊急','sources':[str(self.src)],'limit_mb':150,'priority':1,'frequency':'manual','skip_cache':True}
  for e in (self.old,self.new):
   s=e.settings(); s['share']=str(self.share); s['network_only']=False; s['share_mb']=12; s['plans']=[self.plan]; e.save(s)
  self.dest=Path(self.new.settings()['destination'])
 def tearDown(self): self.tmp.cleanup()
 def output(self,name): return [p for p in self.dest.rglob(name) if p.is_file()]
 def test_transfer_incremental_conflict_zero(self):
  # Lower batch size to exercise quota in a fast integration test.
  oldbatch=engine.BATCH; engine.BATCH=8*MB
  try:
   data=os.urandom(13*MB); (self.src/'big.bin').write_bytes(data)
   (self.src/'empty').touch(); (self.src/'重要.txt').write_text('hello')
   (self.src/'node_modules').mkdir(); (self.src/'node_modules'/'skip').write_text('skip')
   self.old.backup(self.plan)
   for _ in range(10):
    self.old.transport(); self.assertLessEqual(sum(p.stat().st_size for p in (self.share/'RelaySafe-v1').iterdir()),12*MB)
    self.new.receive(); self.old.transport()
   self.assertEqual(self.output('big.bin')[0].read_bytes(),data)
   self.assertEqual(self.output('empty')[0].stat().st_size,0)
   self.assertEqual(self.output('重要.txt')[0].read_text(),'hello')
   self.assertFalse(self.output('skip'))
   num=len(self.old.snapshot()['packages']); self.old.backup(self.plan)
   self.assertEqual(len(self.old.snapshot()['packages']),num)
   (self.src/'重要.txt').write_text('changed')
   self.old.backup(self.plan); self.old.transport(); self.new.receive(); self.old.transport()
   self.assertEqual(self.output('重要.txt')[0].read_text(),'hello')
   self.assertTrue(any(p.read_text()=='changed' for p in self.dest.rglob('重要~*.txt')))
   self.assertTrue(all(p['status']=='acked' for p in self.old.snapshot()['packages']))
   self.assertEqual((self.src/'big.bin').read_bytes(),data)
  finally: engine.BATCH=oldbatch
 def test_corrupt_kept(self):
  (self.src/'file').write_bytes(b'abc')
  self.old.backup(self.plan); self.old.transport()
  p=next((self.share/'RelaySafe-v1').glob('*.relay')); p.write_bytes(b'bad')
  self.new.receive(); self.assertTrue(p.exists()); self.assertFalse(self.output('file'))
 def test_quota_resume(self):
  self.plan['limit_mb']=9
  data=os.urandom(17*MB); (self.src/'large').write_bytes(data)
  for i in range(8):
   self.old.backup(self.plan); self.old.transport(); self.new.receive(); self.old.transport()
  self.assertEqual(self.output('large')[0].read_bytes(),data)
if __name__=='__main__': unittest.main()
