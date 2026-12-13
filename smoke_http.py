"""Optional HTTP/UI static smoke test, no browser required."""
import subprocess,tempfile,sys,json,re,urllib.request,time
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
    proc=subprocess.Popen([sys.executable,'app.py','--data-dir',d,'--no-browser'],stdout=subprocess.PIPE,text=True)
    try:
        url=proc.stdout.readline().strip().split()[-1]
        html=urllib.request.urlopen(url).read().decode()
        token=re.search("const token='([^']+)'",html)[1]
        def req(path,data=None):
            r=urllib.request.Request(url+path,data=json.dumps(data).encode() if data is not None else None,headers={'X-Relay-Token':token,'Content-Type':'application/json'})
            return json.load(urllib.request.urlopen(r))
        s=req('state')['settings']; assert s['role']=='sender'
        assert 'guide_update' in {t['id'] for t in req('state')['tips']['home']}
        rec=req('recommendations',{'mode':'emergency'});assert rec['role']=='sender' and isinstance(rec['groups'],list)
        assert req('state')['settings']==s
        src=Path(d).parent/'relaysafe-smoke-source'; src.mkdir(exist_ok=True)
        (src/'a.txt').write_text('test')
        try:
            s['plans']=[{'id':'a'*32,'name':'P1','sources':[str(src)],'limit_mb':20,'frequency':'manual','priority':1}]
            share=Path(d)/'test-share';share.mkdir()
            assert req('check-share',{'path':str(share),'network_only':False})['free']>=0
            assert not list(share.iterdir()), 'probe should leave no file'
            s['onboarding_completed']=True
            assert req('settings',s)['ok'];assert req('state')['settings']['onboarding_completed'] is True; assert req('backup',{'id':'a'*32})['ok']
            for i in range(100):
                st=req('state')
                if not st['busy']: break
                time.sleep(.05)
            assert st['stats']['packages']
            assert '新手引導' in html and '備份計畫' in html
            assert req('quit',{})['ok']
        finally:
            (src/'a.txt').unlink(missing_ok=True); src.rmdir()
    finally:
        proc.terminate(); proc.wait(timeout=10)
print('HTTP smoke test passed')
