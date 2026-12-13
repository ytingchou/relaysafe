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
def app(root,env=None):
    log=root.parent/(root.name+'.log')
    with log.open('w',encoding='utf-8') as out:
        proc=subprocess.Popen([str(EXE),'--data-dir',str(root),'--no-browser'],stdout=out,stderr=subprocess.STDOUT,env=env)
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
    missing_root=base/'NotCovered';missing_root.mkdir();(missing_root/'new.txt').write_text('synthetic missing file')
    env=os.environ.copy();env['LOCALAPPDATA']=str(base/'Local');env['APPDATA']=str(base/'Roaming')
    demo_home=base/'DemoHome';demo_docs=demo_home/'Documents';demo_docs.mkdir(parents=True)
    (demo_docs/'important.txt').write_text('Synthetic important document')
    env['USERPROFILE']=str(demo_home);env['HOME']=str(demo_home)
    (Path(env['APPDATA'])/'Code'/'Backups').mkdir(parents=True)

    chrome=Path(env['LOCALAPPDATA'])/'Google'/'Chrome'/'User Data'/'Default'
    chrome.mkdir(parents=True)
    (chrome/'Bookmarks').write_text(json.dumps({'roots':{'bookmark_bar':{'type':'folder','name':'Demo bookmarks','children':[{'type':'url','name':'Example','url':'https://example.com/'}]}}}),encoding='utf-8')
    quick=Path(env['APPDATA'])/'Microsoft'/'Windows'/'Recent'/'AutomaticDestinations'/'f01b4d95cf55d32a.automaticDestinations-ms'
    quick.parent.mkdir(parents=True);quick.write_bytes(b'Quick Access test fixture')
    (source/'excluded.tmp').write_text('excluded')
    raw=source/'Chrome Passwords.csv';raw.write_bytes(b'name,url,username,password\nTest,https://example.invalid,user,SYNTHETIC_TEST_ONLY\n')
    passphrase='synthetic migration test only'
    browser=p.chromium.launch(headless=True,args=['--no-proxy-server'])
    options={'viewport':{'width':1440,'height':1020},'device_scale_factor':1,'locale':'zh-TW'}
    with app(base/'Old-PC',env) as url:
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
        assert page.get_by_text('本版新增遷移保護').is_visible()
        screenshot(page,'01-welcome.png')
        # Dismiss before save must leave no changes, and accessible from sidebar.
        page.get_by_role('button',name='稍後設定').click()
        assert not api(page,'/state')['settings'].get('onboarding_completed')
        page.locator('[data-tip-id=guide_update]').wait_for()
        page.locator('nav button').filter(has_text='新手引導').click()
        page.locator('#gsender').click();next_step(page)
        next_step(page);assert '請填寫' in page.locator('#gerror').inner_text()
        page.locator('#gshare').fill(str(shared));page.locator('#gsharemb').fill('300')
        assert page.locator('#gnetworkonly').is_checked()
        page.locator('#gcheckbtn').click()
        page.wait_for_function("()=>document.querySelector('#gerror')?.textContent.includes('公司模式只允許網路磁碟')")
        screenshot(page,'14-network-policy.png')
        page.locator('#gnetworkonly').uncheck()
        page.locator('#gcheckbtn').click()
        page.wait_for_function("()=>document.querySelector('#gcheck')?.textContent.includes('讀寫測試通過')")
        assert not list(shared.iterdir())
        screenshot(page,'02-shared-drive.png')
        next_step(page)
        # Quick route to importing plans keeps all settings as drafts.
        page.locator('#guide-later-profile').click()
        assert not page.locator('#gcreate').is_checked()
        next_step(page)
        assert page.locator('[data-guide-next=profile] input').is_checked()
        assert not api(page,'/state')['settings'].get('onboarding_completed')
        page.get_by_role('button',name='上一步').click()
        page.locator('#gcreate').check()
        page.locator('#gsources').fill(str(source))
        page.locator('#gexclude').fill('*.tmp')
        page.get_by_role('button',name='樹狀選取 / Chrome / Quick Access').click()
        panel=page.locator('#gsources-picker')
        panel.get_by_text('Chrome 書籤 · Default',exact=True).wait_for()
        panel.get_by_text('Chrome 書籤 · Default',exact=True).locator('..').locator('input').check()
        panel.get_by_text('Windows Quick Access',exact=False).locator('..').locator('input').check()
        panel.locator('[data-path]').fill(str(source))
        panel.locator('[data-open]').click()
        panel.get_by_text('sample-document.txt',exact=False).wait_for()
        screenshot(page,'10-source-picker.png')
        panel.locator('[data-apply]').click()
        page.get_by_role('button',name='預覽容量與重複來源').click()
        page.wait_for_function("()=>document.querySelector('#gsources-preview')?.textContent.includes('4 個檔案')")
        screenshot(page,'11-source-preview.png')
        screenshot(page,'03-first-plan.png')
        next_step(page);page.get_by_text('準備好了，確認你的設定').wait_for()
        screenshot(page,'04-confirmation.png')
        page.locator('[data-guide-next=profile]').scroll_into_view_if_needed();screenshot(page,'22-guide-next-actions.png')
        # Back preserves all form values and does not save partial settings.
        page.get_by_role('button',name='上一步').click()
        assert str(source) in page.locator('#gsources').input_value()
        assert page.locator('#gexclude').input_value()=='*.tmp'
        assert not api(page,'/state')['settings'].get('onboarding_completed')
        next_step(page)
        page.locator('[data-guide-next=profile] input').check()
        next_step(page)
        wait_state(page,lambda s:s['settings'].get('onboarding_completed'))
        page.locator('#profileflow').wait_for()
        assert api(page,'/state')['settings']['onboarding_revision']==7
        assert not api(page,'/state')['stats']['packages']
        page.get_by_role('button',name='關閉',exact=True).click()
        page.locator('#modal').wait_for(state='hidden')
        state=api(page,'/state')['settings'];assert len(state['plans'])==1
        assert set(state['plans'][0]['sources'])=={str(source),str(chrome/'Bookmarks'),str(quick)}
        assert state['plans'][0]['exclude']==['*.tmp']
        # First run is complete: refresh should not automatically reopen the modal.
        page.reload();page.get_by_role('heading',name='你的資料，安心接力。').wait_for()
        assert not page.locator('#modal').is_visible()
        upgrade=api(page,'/state')['settings'];upgrade['onboarding_revision']=6
        assert api(page,'/settings',upgrade)['ok'];page.reload()
        page.locator('[data-tip-id=guide_update]').wait_for()
        assert not page.locator('#modal').is_visible()
        page.locator('[data-tip-id=guide_update] button').click();page.locator('#gsender').wait_for()
        page.get_by_role('button',name='稍後設定').click()
        upgrade['onboarding_revision']=7;assert api(page,'/settings',upgrade)['ok'];page.evaluate('refresh()')
        page.locator('[data-page=plans]').click()
        page.locator('[data-tip-id=profile]').wait_for(state='attached')
        page.locator('.context-tips-more summary').click()
        page.locator('[data-tip-id=profile] button').click()
        page.locator('#profileflow').wait_for()
        page.get_by_role('button',name='關閉',exact=True).click()
        # Smart plan wizard consumes actual discovered paths, preserves existing plan,
        # does not auto-start backup or transfer, and marks covered sources.
        page.locator('#smartNav').click()
        page.locator('#smartflow [data-smart-group]').first.wait_for()
        page.get_by_role('button',name='換新電腦',exact=False).click()
        page.locator('#smartmode-migration').wait_for()
        page.locator('[data-smart-group=documents]').wait_for()
        screenshot(page,'12-smart-planner.png')
        # Chrome and Quick Access already selected in initial plan remain opt-in/covered.
        covered=page.locator('[data-smart-group=browser] input[data-smart-source]')
        assert covered.count() and not covered.first.is_checked()
        for box in page.locator('[data-smart-source]').all():
            if box.is_checked():box.uncheck()
        doc=page.locator('[data-smart-group=documents] .smart-source').filter(has_text=str(demo_docs))
        doc.locator('input').check()
        page.locator('[data-smart-limit=documents]').fill('100')
        page.locator('#smartSave').click()
        wait_state(page,lambda s:len(s['settings']['plans'])==2)
        page.locator('#modal').wait_for(state='hidden')
        created=api(page,'/state')
        assert created['settings']['plans'][0]['id']==state['plans'][0]['id']
        assert created['settings']['plans'][1]['sources']==[str(demo_docs)]
        assert created['settings']['plans'][1]['frequency']=='manual' and not created['settings']['plans'][1]['auto_send']
        assert not created['stats']['packages'] and not created['busy']
        page.locator('#smartNav').click()
        page.locator('[data-smart-group=documents]').wait_for()
        doc=page.locator('[data-smart-group=documents] .smart-source').filter(has_text=str(demo_docs))
        assert not doc.locator('input').is_checked() and '可能已涵蓋' in doc.inner_text()
        screenshot(page,'13-smart-coverage.png')
        page.get_by_role('button',name='取消，不儲存').click()
        assert len(api(page,'/state')['settings']['plans'])==2
        # Explicitly encrypt a synthetic Chrome CSV; no real credentials or plaintext sent.
        page.locator('nav button').filter(has_text='密碼安全備份').click()
        page.locator('#passwordCsv').wait_for();screenshot(page,'15-password-vault.png')
        page.locator('#passwordCsv').fill(str(raw))
        page.locator('#passwordPass').fill(passphrase);page.locator('#passwordConfirm').fill(passphrase)
        page.locator('#passwordConsent').check();page.locator('#passwordGo').click()
        wait_state(page,lambda s:len(s['settings']['plans'])==3)
        page.wait_for_function("()=>document.querySelector('#passwordResult')?.textContent.includes('加密成功')")
        vault_plan=next(x for x in api(page,'/state')['settings']['plans'] if x.get('kind')=='chrome_password_vault')
        assert b'SYNTHETIC_TEST_ONLY' not in Path(vault_plan['sources'][0]).read_bytes()
        page.get_by_role('button',name='關閉',exact=True).click()
        # Export schedules, exclude secret plan, import with new IDs and safe defaults.
        page.locator('nav button').filter(has_text='計畫匯入／匯出').click()
        with page.expect_download() as dl:
            page.get_by_role('button',name='匯出計畫 JSON').click()
        profile_file=base/'plans.json';dl.value.save_as(str(profile_file))
        profile=json.loads(profile_file.read_text(encoding='utf-8'));assert len(profile['plans'])==2 and 'SYNTHETIC_TEST_ONLY' not in json.dumps(profile)
        page.locator('#profileFile').set_input_files(str(profile_file))
        page.locator('[data-plan-import]').first.wait_for();screenshot(page,'16-plan-profile.png')
        page.locator('[data-plan-import]').nth(1).uncheck()
        page.locator('#profileApply').click()
        wait_state(page,lambda s:len(s['settings']['plans'])==4)
        page.get_by_role('button',name='關閉',exact=True).click()
        # Prepare real test payload and publish onto the shared directory.
        assert api(page,'/backup',{'id':state['plans'][0]['id']})['ok'];assert wait_idle(page)['stats']['packages']
        assert api(page,'/backup',{'id':vault_plan['id']})['ok'];wait_idle(page)
        page.locator('[data-page=home]').click();screenshot(page,'05-dashboard.png')
        page.locator('[data-page=plans]').click();screenshot(page,'06-plans.png')
        assert api(page,'/send',{})['ok'];wait_idle(page)
        page.locator('[data-page=relay]').click();screenshot(page,'07-relay.png')
        assert not errors,errors
        with app(base/'New-PC',env) as receive_url:
            rctx=browser.new_context(**options);receiver=rctx.new_page()
            receiver.goto(receive_url);receiver.locator('#greceiver').wait_for()
            receiver.locator('#greceiver').click();next_step(receiver)
            receiver.locator('#gshare').fill(str(shared));receiver.locator('#gnetworkonly').uncheck()
            receiver.locator('#gdest').fill(str(destination));next_step(receiver)
            receiver.locator('#gauto').wait_for()
            receiver.locator('#gmappings').fill(str(source)+' => MappedWork')
            screenshot(receiver,'08-receiver-setup.png')
            receiver.locator('#gmappings').scroll_into_view_if_needed();screenshot(receiver,'23-guide-restore-mapping.png')
            next_step(receiver)
            assert receiver.locator('[data-guide-next=relay] input').is_checked()
            receiver.locator('[data-guide-next=migration] input').check()
            next_step(receiver)
            wait_state(receiver,lambda s:s['settings'].get('onboarding_completed'))
            receiver.locator('#modal').wait_for(state='hidden')
            s=api(receiver,'/state')['settings'];assert s['role']=='receiver' and s['destination']==str(destination)
            assert s['restore_mappings']==[{'from':str(source),'to':'MappedWork'}]
            receiver.get_by_role('heading',name='遷移控制中心').wait_for()
            # Explicit mapping is relative to the safe restore root; not the absolute old path.
            receiver.locator('[data-page=settings]').click()
            assert receiver.locator('#restoreMappings').input_value()==str(source)+' => MappedWork'
            screenshot(receiver,'21-path-mapping.png')
            receiver.get_by_role('button',name='儲存設定').click()
            wait_state(receiver,lambda s:bool(s['settings'].get('restore_mappings')))
            assert api(receiver,'/receive',{})['ok'];wait_idle(receiver)
            restored=destination/'MappedWork'/'sample-document.txt';assert restored.is_file(), {'restored_paths':[str(x.relative_to(destination)) for x in destination.rglob('*')], 'source':str(source),'canonical':str(source.resolve()),'state':api(receiver,'/state')['settings']}
            assert restored.read_bytes()==(source/'sample-document.txt').read_bytes()
            assert api(receiver,'/state')['stats']['restored']==5
            assert not list(destination.rglob('*.csv'))
            assert not list(destination.rglob('excluded.tmp'))
            assert list(destination.rglob(quick.name))[0].read_bytes()==quick.read_bytes()
            res=api(receiver,'/export-bookmarks',{});assert len(res['files'])==1 and 'https://example.com/' in Path(res['files'][0]).read_text(encoding='utf-8')
            receiver.locator('nav button').filter(has_text='密碼安全備份').click()
            receiver.locator('#passwordVault').wait_for();screenshot(receiver,'17-password-restore.png')
            receiver.locator('#passwordPass').fill('incorrect synthetic password phrase')
            receiver.locator('#passwordConsent').check();receiver.locator('#passwordGo').click()
            receiver.wait_for_function("()=>document.querySelector('#passwordResult')?.textContent.includes('密語錯誤')")
            receiver.locator('#passwordPass').fill(passphrase);receiver.locator('#passwordGo').click()
            receiver.wait_for_function("()=>document.querySelector('#passwordResult')?.textContent.includes('已解密到本機')")
            private=Path(env['LOCALAPPDATA'])/'RelaySafe'/'private-import'
            outputs=list(private.glob('*.csv'));assert len(outputs)==1 and outputs[0].read_bytes()==raw.read_bytes()
            receiver.get_by_role('button',name='關閉',exact=True).click()
            receiver.locator('[data-page=home]').click();screenshot(receiver,'09-receiver-dashboard.png')
            # Verify receiver's existing files against recorded fragment hashes.
            receiver.locator('[data-page=migration]').click()
            receiver.get_by_role('button',name='重新校驗還原資料').click()
            result=wait_state(receiver,lambda s:s.get('audit') and not s['busy'])['audit']
            assert result['summary']['verified']['files']==5
            receiver.get_by_text('最新盤點：接收端').wait_for()
            screenshot(receiver,'19-restore-verification.png')
            receiver.locator('[data-tip-id=audit_complete]').wait_for(state='attached')
            # Collect all verified ACKs and create a matching source inventory report.
            assert api(page,'/send',{})['ok'];wait_idle(page)
            page.locator('[data-page=migration]').click()
            page.locator('#migrationPlan').select_option(state['plans'][0]['id'])
            page.get_by_role('button',name='盤點選取計畫').click()
            result=wait_state(page,lambda s:s.get('audit') and not s['busy'])['audit']
            assert result['summary']['acknowledged']['files']==4
            page.get_by_text('最新盤點：',exact=False).wait_for()
            screenshot(page,'18-migration-control.png')
            page.locator('#uncoveredScope').fill(str(missing_root))
            page.get_by_role('button',name='開始偵測').click()
            result=wait_state(page,lambda s:s.get('uncovered') and not s['busy'])['uncovered']
            assert result['uncovered']==1 and Path(result['items'][0]['path']).name=='new.txt'
            page.locator('[data-missing]').first.wait_for()
            page.locator('[data-missing]').first.check()
            screenshot(page,'20-missing-file.png')
            page.locator('[data-tip-id=uncovered]').wait_for(state='attached')
            page.locator('.context-tips').scroll_into_view_if_needed();screenshot(page,'24-contextual-tips.png')
            page.get_by_role('button',name='建立遺漏資料 P1 計畫').click()
            wait_state(page,lambda s:any(p['name']=='P1 遺漏資料補救' for p in s['settings']['plans']))
            rctx.close()
        ctx.close()
    browser.close()
print('Onboarding UI tests, receiver round-trip, smart planner, security vault, plan profile, migration audit, path mapping, missing file scan, context-sensitive tips, and twenty-four real UI screenshots passed.')
