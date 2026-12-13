import tempfile,unittest,os,json
from pathlib import Path
from engine import Engine,MB
from network_share import drive_kind,validate_share
from password_vault import encrypt_export,decrypt_export,is_vault_file,is_plain_password_export,local_path
from plan_profiles import export_plans,merge_profile,inspect_profile

class SecureMigrationTests(unittest.TestCase):
 def test_encrypted_roundtrip_and_raw_guard(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);src=root/'src';src.mkdir();csv=src/'Chrome Passwords.csv';csv.write_bytes(b'name,url,username,password\nTest,https://example.invalid,a,PLACEHOLDER_TEST_CREDENTIAL\n')
   old=Engine(root/'old');new=Engine(root/'new');share=root/'share';share.mkdir()
   phrase='this is only synthetic test phrase'
   vault=encrypt_export(csv,phrase,old.root/'password-vault')
   self.assertTrue(is_vault_file(vault));self.assertTrue(is_plain_password_export(csv));self.assertNotIn(b'PLACEHOLDER_TEST_CREDENTIAL',vault.read_bytes())
   p={'id':'a'*32,'name':'test','sources':[str(src),str(vault)],'priority':1,'limit_mb':100,'frequency':'manual'}
   for e in (old,new):
    s=e.settings();s.update(share=str(share),network_only=False,plans=[p]);e.save(s)
   self.assertEqual([x[0] for x in old.scan(p)],[vault])
   old.backup(p);old.transport();new.receive();old.transport()
   dest=Path(new.settings()['destination']);received=next(dest.rglob('*.rspw'));self.assertEqual(received.read_bytes(),vault.read_bytes())
   with self.assertRaises(ValueError):decrypt_export(received,'incorrect password phrase',root/'private')
   self.assertFalse((root/'private').exists())
   restored=decrypt_export(received,phrase,root/'private');self.assertEqual(restored.read_bytes(),csv.read_bytes())
   self.assertFalse(list(dest.rglob('*.csv')))
 def test_network_classification(self):
  f=lambda root:{'Z:\\':4,'C:\\':3,'E:\\':2}.get(root,1)
  self.assertEqual(drive_kind(r'Z:\Share',True,f),'network')
  self.assertEqual(drive_kind(r'\\server\share\x',True,f),'network')
  self.assertEqual(drive_kind(r'C:\Temp',True,f),'local')
  self.assertEqual(drive_kind(r'E:\USB',True,f),'removable')
  self.assertEqual(drive_kind(r'Q:\Unknown',True,f),'unknown')
 def test_portable_profiles(self):
  with tempfile.TemporaryDirectory() as d:
   p={'id':'a'*32,'name':'One','sources':[str(Path(d)/'source')],'limit_mb':100,'priority':1,'frequency':'daily','auto_send':True,'skip_cache':True,'exclude':['*.tmp'],'last_run':100}
   secret={**p,'name':'Password','kind':'chrome_password_vault','sources':[str(Path(d)/'secret.rspw')]}
   s={'plans':[p,secret],'share':'secret-share','destination':'secret-dest'}
   data=export_plans(s);self.assertEqual(len(data['plans']),1);self.assertNotIn('last_run',data['plans'][0]);self.assertNotIn('share',data)
   added=merge_profile(s,data,[0]);self.assertEqual(added,['One（2）']);self.assertEqual(s['plans'][-1]['frequency'],'manual');self.assertFalse(s['plans'][-1]['auto_send']);self.assertNotEqual(s['plans'][-1]['id'],p['id'])
if __name__=='__main__':unittest.main()
