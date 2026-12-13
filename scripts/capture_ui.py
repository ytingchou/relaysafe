"""Capture actual compiled application UI with synthetic data, and test onboarding.

Uses Playwright only in CI, never packaged into the application.
"""
import json, os, re, subprocess, tempfile, time, urllib.request
from contextlib import contextmanager
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
EXE=ROOT/'dist'/'RelaySafe'/'RelaySafe.exe'
OUT=ROOT/'docs'/'screenshots'
OUT.mkdir(parents=True,exist_ok=True)

@contextmanager
def app(root):
    log=root.parent/(root.name+'.log')
    with log.open('w',encoding='utf-8') as out:
        proc=subprocess.Popen([str(EXE),'--data-dir',str(root),'--no-browser'],stdout=out,stderr=subprocess.STDOUT)
        try:
            url=None
            for _ in range(240):
                if proc.poll() is not None: raise RuntimeError('EXE exited: '+log.read_text(errors='replace'))
                m=re.search(r'http://127\.0\.0\.1:\d+/',log.read_text(errors='replace'))
                if m: url=m[0]; break
                time.sleep(.25)
            if not url: raise RuntimeError('EXE did not start')
            yield url
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)

def screenshot(page,name):
    page.screenshot(path=str(OUT/name),animations='disabled',full_page=False)

def api(page,path,data=None):
    return page.evaluate("""async ([path,data])=>await api(path,data===null?undefined:data)""",[path,data])

def wait_state(page,predicate,timeout=60):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        state=api(page,'/state')
        if predicate(state): return state
        time.sleep(.1)
    raise RuntimeError('Timed out waiting for app state: '+str(state))

def wait_idle(page):
    state=wait_state(page,lambda s:not s['busy'])
    page.evaluate('refresh()')
    return state

def next_step(page):
    page.locator('#gnext').click()

with tempfile.TemporaryDirectory(prefix='RelaySafe-demo-') as tmp, sync_playwright() as p:
    base=Path(tmp)
    shared=base/'Shared-300MB';shared.mkdir()
    source=base/'Work';source.mkdir()
    (source/'sample-document.txt').write_text('This is test data, not a real document.\n',encoding='utf-8')
    (source/'sample-project.bin').write_bytes(os.urandom(9_000_000))
    destination=base/'Recovered';destination.mkdir()
    browser=p.chromium.launch(headless=True,args=['--no-proxy-server'])
    options={'viewport':{'width':1440,'height':1020},'device_scale_factor':1,'locale':'zh-TW'}
    with app(base/'Old-PC') as url:
        ctx=browser.new_context(**options);page=ctx.new_page()
        errors=[]
        page.on('pageerror',lambda e:(errors.append(str(e)),print('Browser error:',e,flush=True)))
        page.on('console',lambda msg:print('Browser console:',msg.type,msg.text,flush=True) if msg.type=='error' else None)
        response=page.goto(url)
        print('App response:',response.status if response else None,flush=True)
        try:
            page.locator('#gsender').wait_for(timeout=15000)
        except Exception:
            print('DOM diagnostics:',page.locator('body').inner_text()[:2500],flush=True)
            print('Secure context:',page.evaluate('window.isSecureContext'),flush=True)
            print('API state:',api(page,'/state'),flush=True)
            raise
        screenshot(page,'01-welcome.png')
        # Dismiss before save must leave no changes, and accessible from sidebar.
        page.get_by_role('button',name='稍後設定').click()
        assert not api(page,'/state')['settings'].get('onboarding_completed')
        page.locator('nav button').filter(has_text='新手引導').click()
        page.locator('#gsender').click();next_step(page)
        next_step(page);assert '請填寫' in page.locator('#gerror').inner_text()
        page.locator('#gshare').fill(str(shared));page.locator('#gsharemb').fill('300')
        page.locator('#gcheckbtn').click()
        page.wait_for_function("()=>document.querySelector('#gcheck')?.textContent.includes('讀寫測試通過')")
        assert not list(shared.iterdir())
        screenshot(page,'02-shared-drive.png')
        next_step(page)
        page.locator('#gsources').fill(str(source))
        screenshot(page,'03-first-plan.png')
        next_step(page);page.get_by_text('準備好了，確認你的設定').wait_for()
        screenshot(page,'04-confirmation.png')
        # Back preserves all form values and does not save partial settings.
        page.get_by_role('button',name='上一步').click()
        assert page.locator('#gsources').input_value()==str(source)
        assert not api(page,'/state')['settings'].get('onboarding_completed')
        next_step(page);next_step(page)
        wait_state(page,lambda s:s['settings'].get('onboarding_completed'))
        page.locator('#modal').wait_for(state='hidden')
        state=api(page,'/state')['settings'];assert len(state['plans'])==1
        assert state['plans'][0]['sources']==[str(source)]
        # First run is complete: refresh should not automatically reopen the modal.
        page.reload();page.get_by_role('heading',name='你的資料，安心接力。').wait_for()
        assert not page.locator('#modal').is_visible()
        # Prepare real test payload and publish onto the shared directory.
        assert api(page,'/backup',{'id':state['plans'][0]['id']})['ok'];assert wait_idle(page)['stats']['packages']
        page.locator('[data-page=home]').click();screenshot(page,'05-dashboard.png')
        page.locator('[data-page=plans]').click();screenshot(page,'06-plans.png')
        assert api(page,'/send',{})['ok'];wait_idle(page)
        page.locator('[data-page=relay]').click();screenshot(page,'07-relay.png')
        assert not errors,errors
        with app(base/'New-PC') as receive_url:
            rctx=browser.new_context(**options);receiver=rctx.new_page()
            receiver.goto(receive_url);receiver.locator('#greceiver').wait_for()
            receiver.locator('#greceiver').click();next_step(receiver)
            receiver.locator('#gshare').fill(str(shared))
            receiver.locator('#gdest').fill(str(destination));next_step(receiver)
            receiver.locator('#gauto').wait_for()
            screenshot(receiver,'08-receiver-setup.png')
            next_step(receiver);next_step(receiver)
            wait_state(receiver,lambda s:s['settings'].get('onboarding_completed'))
            receiver.locator('#modal').wait_for(state='hidden')
            s=api(receiver,'/state')['settings'];assert s['role']=='receiver' and s['destination']==str(destination)
            assert api(receiver,'/receive',{})['ok'];wait_idle(receiver)
            restored=list(destination.rglob('sample-document.txt'));assert restored and restored[0].read_bytes()==(source/'sample-document.txt').read_bytes()
            assert api(receiver,'/state')['stats']['restored']>=2
            receiver.locator('[data-page=home]').click();screenshot(receiver,'09-receiver-dashboard.png')
            rctx.close()
        ctx.close()
    browser.close()
print('Onboarding UI tests, receiver round-trip, and nine real UI screenshots passed.')
