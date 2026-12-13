"""Run the packaged Windows EXE, then verify UI and API work."""
import os, subprocess, tempfile, time, json, re, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
exe=ROOT/'dist'/'RelaySafe'/'RelaySafe.exe'
with tempfile.TemporaryDirectory() as d:
    root=Path(d); log=root/'stdout.log'
    with log.open('w',encoding='utf-8') as out:
        p=subprocess.Popen([str(exe),'--data-dir',str(root/'data'),'--no-browser'],stdout=out,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+60; url=None
            while time.monotonic()<deadline:
                if p.poll() is not None: raise RuntimeError('EXE exited during startup: '+log.read_text(errors='replace'))
                m=re.search(r'http://127\.0\.0\.1:\d+/',log.read_text(errors='replace'))
                if m: url=m[0]; break
                time.sleep(.25)
            if not url: raise RuntimeError('EXE did not start: '+log.read_text(errors='replace'))
            html=urllib.request.urlopen(url,timeout=10).read().decode()
            token=re.search("const token='([^']+)'",html)[1]
            assert 'RelaySafe' in html and '備份計畫' in html
            headers={'X-Relay-Token':token,'Content-Type':'application/json'}
            state=json.load(urllib.request.urlopen(urllib.request.Request(url+'state',headers=headers),timeout=10))
            assert state['settings']['role']=='sender'
            r=urllib.request.Request(url+'quit',data=b'{}',headers=headers)
            assert json.load(urllib.request.urlopen(r,timeout=10))['ok']
            p.wait(timeout=10)
            assert p.returncode==0
        finally:
            if p.poll() is None: p.terminate(); p.wait(timeout=10)
print('Windows binary smoke test passed')
