"""Local-only desktop-style interface; no external services or dependencies."""
import argparse, os, sys, json, time, threading, secrets, webbrowser, subprocess, shutil, tempfile, uuid
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit
from engine import Engine,default_root,MB,inside,dbopen
from source_tools import system_sources,listing,native_paths,preview,chrome_html
from smart_planner import recommend
from network_share import validate_share,drive_kind
from password_vault import local_path,encrypt_export,decrypt_export,is_vault_file
from plan_profiles import export_plans,inspect_profile,merge_profile
from migration_audit import sender_report,receiver_report,save_report,find_uncovered
from migration_tools import power_status,validate_mappings,adaptive_batch
from smart_tips import contextual_tips

parser=argparse.ArgumentParser()
parser.add_argument('--data-dir',type=Path,default=default_root())
parser.add_argument('--no-browser',action='store_true')
args=parser.parse_args()
lock=threading.RLock(); events=[]; busy=None; audit_result=None; uncovered_result=None; power=power_status(); token=secrets.token_urlsafe(24)
def log(msg):
    with lock:
        events.insert(0,{'at':time.strftime('%H:%M:%S'),'message':str(msg)})
        del events[150:]
        # Local bounded history survives restart. Never written to the shared drive.
        try:
            path=args.data_dir/'activity.jsonl'
            if path.exists() and path.stat().st_size>2*MB:
                previous=args.data_dir/'activity.previous.jsonl'
                os.replace(path,previous)
            with path.open('a',encoding='utf-8') as f: f.write(json.dumps(events[0],ensure_ascii=False)+'\n')
        except OSError: pass
# Hold an OS-level lock for the entire process; stale lock file is harmless.
args.data_dir.mkdir(parents=True,exist_ok=True)
instance=(args.data_dir/'instance.lock').open('a+b')
if instance.seek(0,2)==0: instance.write(b'0'); instance.flush()
instance.seek(0)
try:
    if os.name=='nt':
        import msvcrt
        msvcrt.locking(instance.fileno(),msvcrt.LK_NBLCK,1)
    else:
        import fcntl
        fcntl.flock(instance,fcntl.LOCK_EX|fcntl.LOCK_NB)
except OSError: raise SystemExit('RelaySafe is already running for this data directory.')
engine=Engine(args.data_dir,log)
try:
    history=(args.data_dir/'activity.jsonl').read_text(encoding='utf-8').splitlines()[-150:]
    events.extend(reversed([json.loads(line) for line in history]))
except (OSError,ValueError): pass
def launch(name,fn):
    global busy
    with lock:
        if busy: raise ValueError('另一項作業正在執行')
        busy=name; engine.stop.clear()
    def worker():
        global busy
        log(name+' 開始')
        try: fn()
        except Exception as e: log('作業未完成：'+str(e))
        finally:
            with lock: busy=None
            log(name+' 結束')
    threading.Thread(target=worker,daemon=True).start()
def backup(plan,rescue=False):
    result=engine.backup(plan,rescue=rescue)
    s=engine.settings()
    for p in s['plans']:
        if p['id']==plan['id']:
            p['last_run']=time.time(); p['resume']=result is None or bool(result) or engine.stop.is_set()
    engine.save(s)
def auto():
    global power
    while True:
        time.sleep(20)
        with lock:
            old=power;power=power_status()
            if power.get('low') and not old.get('low'):log('電池電量偏低：暫停開始排程備份，優先處理已封裝資料')
            if power.get('critical') and busy:
                engine.stop.set();log('電量極低：安全暫停目前作業，保留已提交封包')
            if busy: continue
            try:
                s=engine.settings()
                if s.get('role')=='receiver':
                    if s.get('auto_receive') and s.get('share'): launch('自動接收',engine.receive)
                    continue
                plans=sorted(s['plans'],key=lambda p:p.get('priority',3))
                selected=[p['id'] for p in plans if p.get('auto_send')]
                def run():
                    if selected and s.get('share'): engine.transport(selected)
                    for p in plans:
                        hrs={'hourly':1,'daily':24,'weekly':168}.get(p.get('frequency'),0)
                        if hrs and not power.get('low') and not engine.stop.is_set() and (p.get('resume') and time.time()-p.get('last_run',0)>60 or time.time()-p.get('last_run',0)>=hrs*3600):
                            backup(p)
                    if selected and s.get('share') and not engine.stop.is_set(): engine.transport(selected)
                if selected and s.get('share') or any(p.get('frequency')!='manual' for p in plans): launch('排程巡檢',run)
            except Exception as e: log('排程錯誤：'+str(e))
def discover():
    home=Path.home(); candidates=[('桌面','Desktop'),('文件','Documents'),('下載','Downloads'),('相片','Pictures'),('影片','Videos')]
    result=[]
    for label,name in candidates:
        for p in [home/name,home/'OneDrive'/name]:
            if p.is_dir(): result.append({'label':label,'path':str(p)})
    if os.name=='nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as k:
                for label,key in [('桌面（重新導向）','Desktop'),('文件（重新導向）','Personal'),('下載（重新導向）','{374DE290-123F-4565-9164-39C4925E467B}')]:
                    try:
                        p=Path(os.path.expandvars(winreg.QueryValueEx(k,key)[0]))
                        if p.is_dir() and str(p) not in [x['path'] for x in result]: result.append({'label':label,'path':str(p)})
                    except OSError: pass
        except OSError: pass
    appdata=os.environ.get('APPDATA','')
    for label,p in [('VS Code 設定',Path(appdata)/'Code'/'User'),('VS Code 未存檔備份（若存在）',Path(appdata)/'Code'/'Backups'),('SSH 設定（敏感，需確認）',home/'.ssh'),('D 槽工作目錄',Path('D:/Work')),('D 槽 Projects',Path('D:/Projects'))]:
        if p.is_dir(): result.append({'label':label,'path':str(p)})
    return result+system_sources()
def browse():
    if os.name=='nt':
        p=subprocess.run(['powershell.exe','-NoProfile','-STA','-Command','Add-Type -AssemblyName System.Windows.Forms; $d=New-Object System.Windows.Forms.FolderBrowserDialog; $d.Description="RelaySafe"; if($d.ShowDialog() -eq "OK"){[Console]::OutputEncoding=[Text.Encoding]::UTF8; $d.SelectedPath}'],capture_output=True,encoding='utf-8',errors='replace')
        return p.stdout.strip()
    return ''
def check_share(path,network_only=None):
    # Explicit user-triggered probe: no directory creation, no changes to existing files.
    if not isinstance(path,str) or not path.strip() or not Path(path).is_absolute():
        raise ValueError('共用碟必須使用完整路徑')
    p=Path(path)
    if network_only is None:network_only=engine.settings().get('network_only',os.name=='nt')
    kind=validate_share(path,network_only,True)
    if p.resolve()==engine.root: raise ValueError('不可將資料庫目錄當中轉站')
    marker=secrets.token_bytes(32)
    try:
        with tempfile.NamedTemporaryFile(prefix='.relaysafe-probe-',suffix='.tmp',dir=p) as f:
            f.write(marker);f.flush();os.fsync(f.fileno());f.seek(0)
            if f.read()!=marker: raise OSError('讀回驗證失敗')
        return {'free':shutil.disk_usage(p).free,'kind':kind,'network_only':bool(network_only)}
    except OSError as e: raise ValueError('共用碟讀寫檢查失敗：'+str(e))
def plan_sources(p):
    if not isinstance(p,dict) or not isinstance(p.get('sources'),list) or len(p['sources'])>1000 or not all(isinstance(x,str) and x.strip() and Path(x).expanduser().is_absolute() for x in p['sources']):raise ValueError('來源必須為完整檔案或資料夾路徑（最多 1000 項）')
    rules=p.get('exclude',[])
    if not isinstance(rules,list) or len(rules)>100 or not all(isinstance(x,str) and 0<len(x.strip())<=500 for x in rules):raise ValueError('排除規則最多 100 條，每條最多 500 字元')
    return p
def export_bookmarks():
    s=engine.settings()
    if s.get('role')!='receiver':raise ValueError('請在新電腦接收完成後匯出')
    dest=Path(s['destination']).resolve()
    made=[];errors=[]
    with dbopen(engine.db) as c:
        rows=c.execute('SELECT rel,final,source FROM versions WHERE done=1 AND final IS NOT NULL').fetchall()
    for row in rows:
        original=Path(row['source']) if row['source'] else None
        legacy=Path(row['rel']).name=='Bookmarks' and any(p.startswith('Chrome_') for p in Path(row['rel']).parts)
        chrome_origin=original is not None and original.name=='Bookmarks' and original.parent.parent.name=='User Data' and any(x.casefold()=='chrome' for x in original.parts)
        if not (legacy or chrome_origin):continue
        source=Path(row['final'])
        if not inside(source,dest) or not source.is_file():continue
        try:
            data=chrome_html(source)
            target=source.with_name(source.name+'-import.html')
            if target.exists():
                if target.read_text(encoding='utf-8')==data:made.append(str(target));continue
                target=source.with_name(source.name+'-import-'+secrets.token_hex(4)+'.html')
            with target.open('x',encoding='utf-8',newline='\n') as f:f.write(data)
            made.append(str(target))
        except (OSError,ValueError,TypeError) as e:errors.append(str(source)+': '+str(e))
    return {'files':made,'errors':errors}
def private_import_dir():
    # Small, temporary plaintext CSV belongs in the current user's local profile,
    # never the network intermediary. It is not retained by RelaySafe as a backup.
    local=os.environ.get('LOCALAPPDATA')
    base=Path(local) if local else engine.root
    return local_path(base/'RelaySafe'/'private-import') if local else local_path(base/'private-import')
def password_status():
    s=engine.settings();rows=[]
    if s.get('role')=='receiver':
        dest=Path(s['destination']).resolve()
        with dbopen(engine.db) as c:
            for r in c.execute('SELECT version,final FROM versions WHERE done=1 AND final IS NOT NULL'):
                p=Path(r['final'])
                if inside(p,dest) and is_vault_file(p):rows.append({'id':r['version'],'name':p.name})
    return {'role':s.get('role','sender'),'private_dir':str(private_import_dir()),'vaults':rows}
def seal_passwords(a):
    s=engine.settings()
    if s.get('role')!='sender':raise ValueError('請在舊電腦執行加密備份')
    if not a.get('confirmed'):raise ValueError('請先確認公司允許密碼匯出及搬遷')
    if not isinstance(a.get('csv'),str) or not a['csv']:raise ValueError('請選取本機 CSV')
    if a.get('passphrase')!=a.get('confirm'):raise ValueError('兩次密語不一致')
    vault=encrypt_export(a['csv'],a.get('passphrase'),engine.root/'password-vault')
    plan=next((p for p in s['plans'] if p.get('kind')=='chrome_password_vault'),None)
    if plan is None:
        plan={'id':uuid.uuid4().hex,'name':'Chrome 密碼（加密）','kind':'chrome_password_vault','sources':[],'priority':1,'limit_mb':100,'frequency':'manual','auto_send':False,'skip_cache':True,'exclude':[]}
        s['plans'].append(plan)
    plan['sources'].append(str(vault))
    plan['frequency']='manual';plan['auto_send']=False
    engine.save(valid(s))
    return {'plan':plan['name'],'vault':vault.name}
def restore_passwords(a):
    s=engine.settings()
    if s.get('role')!='receiver':raise ValueError('請在新電腦進行還原')
    if not a.get('confirmed'):raise ValueError('請確認了解 CSV 明文風險及公司政策')
    with dbopen(engine.db) as c:
        row=c.execute('SELECT final FROM versions WHERE version=? AND done=1',(a.get('id'),)).fetchone()
    if not row or not row['final'] or not inside(row['final'],s['destination']):raise ValueError('找不到已驗證還原的加密封包')
    p=decrypt_export(row['final'],a.get('passphrase'),private_import_dir())
    return {'path':str(p)}
def valid(s):
    if not isinstance(s,dict) or not isinstance(s.get('plans'),list): raise ValueError('無效設定')
    if not 10<=int(s.get('share_mb',0))<=1000000: raise ValueError('共用碟容量至少 10 MB')
    if s.get('role') not in ('sender','receiver'): raise ValueError('請選擇電腦角色')
    import re
    ids=set()
    for p in s['plans']:
        plan_sources(p)
        if not re.fullmatch('[a-f0-9]{32}',p['id']) or p['id'] in ids or not p['name'].strip() or not p['sources'] or not all(isinstance(x,str) and x.strip() for x in p['sources']): raise ValueError('計畫名稱及來源不可空白')
        ids.add(p['id'])
        if not 8<=int(p['limit_mb'])<=10000000 or not 1<=int(p['priority'])<=5 or p['frequency'] not in ('manual','hourly','daily','weekly'): raise ValueError('請檢查計畫容量、優先順序、頻率')
    validate_mappings(s.get('restore_mappings',[]))
    if s.get('share'):validate_share(s['share'],s.get('network_only',os.name=='nt'))
    if not s.get('destination') or not Path(s['destination']).is_absolute(): raise ValueError('還原位置必須使用完整路徑')
    if s.get('share') and Path(s['share']).resolve()==engine.root: raise ValueError('不可將資料庫目錄當中轉站')
    old=engine.settings()
    from engine import dbopen
    with dbopen(engine.db) as c:
        received=c.execute('SELECT count(*) FROM versions').fetchone()[0]
        sent=c.execute('SELECT count(*) FROM packages').fetchone()[0]
    if (received or sent) and old.get('role','sender')!=s['role']: raise ValueError('已有備份資料；若需切換角色，請使用另一個 --data-dir')
    if received and Path(old['destination']).resolve()!=Path(s['destination']).resolve(): raise ValueError('已開始接收，不能直接變更還原目錄；請使用另一個 --data-dir')
    return s
asset=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'ui.html'
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def reply(self,obj,status=200):
        b=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(b)
    def authorized(self):
        return self.headers.get('X-Relay-Token')==token and self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def do_GET(self):
        if self.path=='/':
            if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}': self.send_error(403); return
            html=asset.read_text(encoding='utf-8').replace('__SESSION_TOKEN__',token)
            b=html.encode(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Frame-Options','DENY'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b); return
        if not self.authorized(): self.send_error(403); return
        try:
            if self.path=='/state':
                with lock:
                    settings=engine.settings();stats=engine.snapshot()
                    self.reply({'settings':settings,'stats':stats,'busy':busy,'events':events,'power':power,'audit':audit_result,'uncovered':uncovered_result,'tips':contextual_tips(settings,stats,power,audit_result,uncovered_result,events)})
            elif self.path=='/discover': self.reply(discover())
            elif self.path=='/browse': self.reply({'path':browse()})
            elif self.path=='/system-sources': self.reply(system_sources())
            elif self.path=='/password-status': self.reply(password_status())
            elif self.path=='/plans-export': self.reply(export_plans(engine.settings()))
            else: self.send_error(404)
        except Exception as e: self.reply({'error':str(e)},400)
    def do_POST(self):
        global audit_result,uncovered_result
        if not self.authorized(): self.send_error(403); return
        try:
            n=int(self.headers.get('Content-Length',0))
            if n>1_000_000: raise ValueError('資料過大')
            a=json.loads(self.rfile.read(n) or b'{}')
            if self.path=='/recommendations':
                self.reply(recommend(engine.settings(),engine.snapshot(),discover(),a.get('mode','emergency')));return
            if self.path=='/check-share':
                self.reply(check_share(a.get('path'),a.get('network_only')));return
            if self.path=='/list-directory':
                self.reply(listing(a.get('path',''),a.get('offset',0),a.get('query','')));return
            if self.path=='/native-paths':
                self.reply({'paths':native_paths(a.get('mode'))});return
            if self.path=='/preview':
                self.reply(preview(engine,plan_sources(a)));return
            if self.path=='/export-bookmarks':
                self.reply(export_bookmarks());return
            if self.path=='/plans-preview-import':
                self.reply({'plans':inspect_profile(a.get('profile'))});return
            if self.path=='/password-prepare':
                p=private_import_dir();p.mkdir(parents=True,exist_ok=True);self.reply({'path':str(p)});return
            with lock:
                if self.path=='/stop': engine.stop.set(); self.reply({'ok':True}); return
                if busy: raise ValueError('作業中，請先暫停或等待完成')
                role=engine.settings().get('role','sender')
                if self.path in ('/backup','/send','/rescue') and role!='sender': raise ValueError('只有舊電腦模式可備份及傳送')
                if self.path=='/receive' and role!='receiver': raise ValueError('請在新電腦切換接收模式後操作')
                if self.path=='/audit':
                    def run_audit():
                        global audit_result
                        if role=='receiver':result=receiver_report(engine)
                        else:
                            p=next((x for x in engine.settings()['plans'] if x['id']==a.get('id')),None)
                            if not p:raise ValueError('請選擇計畫')
                            result=sender_report(engine,p)
                        path=save_report(engine,result)
                        audit_result={**result,'items':result['items'][:250],'report_path':path,'item_count':len(result['items'])}
                    audit_result=None
                    launch('遷移完整性盤點',run_audit);self.reply({'ok':True});return
                if self.path=='/find-uncovered':
                    if role!='sender':raise ValueError('請在舊電腦偵測遺漏來源')
                    def run_find():
                        global uncovered_result
                        uncovered_result=find_uncovered(engine,a.get('scope',''),a.get('days',30))
                    uncovered_result=None
                    launch('智慧遺漏偵測',run_find);self.reply({'ok':True});return
                if self.path=='/plans-import':
                    s=engine.settings()
                    if s.get('role')!='sender':raise ValueError('請在舊電腦／備份模式匯入計畫')
                    added=merge_profile(s,a.get('profile'),a.get('selected'),a.get('keep_schedule') is True)
                    engine.save(valid(s));self.reply({'added':added});return
                if self.path=='/password-seal': self.reply(seal_passwords(a));return
                if self.path=='/password-restore': self.reply(restore_passwords(a));return
                if self.path=='/settings': engine.save(valid(a))
                elif self.path=='/backup':
                    p=next(p for p in engine.settings()['plans'] if p['id']==a['id']); launch('備份 · '+p['name'],lambda:backup(p))
                elif self.path=='/rescue':
                    plans=sorted(engine.settings()['plans'],key=lambda p:p['priority'])
                    if not plans: raise ValueError('請先建立備份計畫')
                    def rescue():
                        for p in plans:
                            if engine.stop.is_set(): break
                            backup(p,rescue=True)
                            if engine.settings().get('share') and not engine.stop.is_set(): engine.transport([p['id']])
                    launch('緊急搶救 · 依優先順序',rescue)
                elif self.path=='/send': launch('傳送封包',lambda:engine.transport(a.get('ids')))
                elif self.path=='/receive': launch('接收並驗證',engine.receive)
                elif self.path=='/quit':
                    self.reply({'ok':True}); threading.Thread(target=self.server.shutdown,daemon=True).start(); return
                else: self.send_error(404); return
            self.reply({'ok':True})
        except Exception as e: self.reply({'error':str(e)},400)
def main():
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    url=f'http://127.0.0.1:{server.server_port}/'
    print('RelaySafe:',url,flush=True)
    threading.Thread(target=auto,daemon=True).start()
    if not args.no_browser:
        def openui():
            if os.name=='nt':
                paths=[Path(os.environ.get('PROGRAMFILES(X86)','C:/Program Files (x86)'))/'Microsoft/Edge/Application/msedge.exe',Path(os.environ.get('PROGRAMFILES','C:/Program Files'))/'Microsoft/Edge/Application/msedge.exe']
                for p in paths:
                    if p.exists():
                        subprocess.Popen([str(p),'--app='+url,'--disable-gpu','--user-data-dir='+str(engine.root/'ui-profile')]); return
            webbrowser.open(url)
        threading.Timer(.2,openui).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=='__main__': main()
