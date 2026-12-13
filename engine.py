"""RelaySafe: local, resumable, bounded backup transport. Python stdlib only."""
import os, sys, sqlite3, json, hashlib, time, uuid, zipfile, shutil, pathlib, re, threading, fnmatch
from pathlib import Path
from network_share import ensure_share
from password_vault import is_plain_password_export,is_vault_file
from migration_tools import source_version,excluded_path,rescue_order,adaptive_batch,mapped_path,COMPRESSED

MB = 1_000_000
CHUNK = 4 * MB
BATCH = 48 * MB
SKIP = {'node_modules','__pycache__','.venv','venv','.next','.cache','$recycle.bin','system volume information'}
def digest(b): return hashlib.sha256(b).hexdigest()
def hashfile(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
def atomic_json(p, obj):
    p=Path(p); tmp=p.with_name(p.name+'.tmp')
    with open(tmp,'w',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,p)
def safe_component(s):
    s=re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', str(s)).strip(' .') or '_'
    if s.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}: s='_'+s
    return s[:180]
def inside(p,root):
    try: Path(p).resolve().relative_to(Path(root).resolve()); return True
    except (ValueError,OSError): return False
def is_link(p):
    try: return p.is_symlink() or bool(getattr(p.lstat(),'st_file_attributes',0)&0x400)
    except OSError: return True
def source_label(p):
    if p.name=='Bookmarks' and p.parent.parent.name=='User Data':
        return 'Chrome_'+safe_component(p.parent.name)+'_'+digest(str(p).encode())[:8]
    if p.name=='f01b4d95cf55d32a.automaticDestinations-ms':
        return 'Windows_Quick_Access_'+digest(str(p).encode())[:8]
    return safe_component(p.drive.replace(':','') or 'root')+'_'+safe_component(p.name)+'_'+digest(str(p).encode())[:8]
def relay_dir(share): return Path(share)/'RelaySafe-v1'
def default_root():
    if os.name=='nt':
        if Path('D:/').is_dir(): return Path('D:/RelaySafe')
        return Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'RelaySafe'
    return Path.home()/'.relaysafe'
def dbopen(p):
    c=sqlite3.connect(p,timeout=30); c.row_factory=sqlite3.Row
    c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA synchronous=FULL')
    return c
class Engine:
    def __init__(self,root,notify=lambda x:None):
        self.root=Path(root).resolve(); self.root.mkdir(parents=True,exist_ok=True)
        self.stage=self.root/'packages'; self.stage.mkdir(exist_ok=True)
        self.log=notify; self.stop=threading.Event(); self.config=self.root/'settings.json'
        self.db=self.root/'ledger.sqlite'
        with dbopen(self.db) as c:
            c.executescript("""
              CREATE TABLE IF NOT EXISTS progress (version TEXT PRIMARY KEY, offset INTEGER, completed INTEGER);
              CREATE TABLE IF NOT EXISTS packages (id TEXT PRIMARY KEY, plan TEXT, size INTEGER, sha TEXT, status TEXT, ts REAL);
              CREATE TABLE IF NOT EXISTS package_parts (package TEXT,version TEXT,off INTEGER,size INTEGER,sha TEXT,PRIMARY KEY(package,version,off));
              CREATE INDEX IF NOT EXISTS package_parts_sha ON package_parts(sha,size);
              CREATE INDEX IF NOT EXISTS package_parts_version ON package_parts(version);
              CREATE TABLE IF NOT EXISTS metrics (key TEXT PRIMARY KEY,value REAL);
              CREATE TABLE IF NOT EXISTS received (id TEXT PRIMARY KEY, sha TEXT);
              CREATE TABLE IF NOT EXISTS versions (version TEXT PRIMARY KEY, total INTEGER, rel TEXT, mtime INTEGER, final TEXT, done INTEGER DEFAULT 0);
              CREATE TABLE IF NOT EXISTS parts (version TEXT, off INTEGER, size INTEGER, sha TEXT, PRIMARY KEY(version,off));
              CREATE INDEX IF NOT EXISTS parts_sha ON parts(sha,size);
            """)
            columns={r[1] for r in c.execute('PRAGMA table_info(packages)')}
            for name,typ in [('wire_sha','TEXT'),('wire_size','INTEGER'),('force_full','INTEGER DEFAULT 0')]:
                if name not in columns:c.execute('ALTER TABLE packages ADD COLUMN '+name+' '+typ)
            if 'source' not in {r[1] for r in c.execute('PRAGMA table_info(versions)')}:c.execute('ALTER TABLE versions ADD COLUMN source TEXT')
        if not self.config.exists():
            atomic_json(self.config,{'share':'','share_mb':300,'destination':str(self.root/'restored'),'auto_receive':False,'role':'sender','network_only':os.name=='nt','plans':[]})
    def settings(self): return json.loads(self.config.read_text(encoding='utf-8'))
    def save(self,s): atomic_json(self.config,s)
    def snapshot(self):
        with dbopen(self.db) as c:
            rows=[dict(r) for r in c.execute('SELECT * FROM packages ORDER BY ts')]
            done=c.execute('SELECT COUNT(*) FROM versions WHERE done=1').fetchone()[0]
            metrics={r['key']:r['value'] for r in c.execute('SELECT * FROM metrics')}
        return {'packages':rows,'restored':done,'root':str(self.root),'free':shutil.disk_usage(self.root).free,'metrics':metrics}
    def metric(self,key):
        with dbopen(self.db) as c:
            r=c.execute('SELECT value FROM metrics WHERE key=?',(key,)).fetchone()
        return r['value'] if r else 0
    def scan(self,plan,cancel=None,report=None):
        settings=self.settings()
        exclusions=[self.root]+[Path(x).resolve() for x in [settings.get('share'),settings.get('destination')] if x]
        cancelled=cancel or self.stop.is_set
        report=report or self.log
        patterns=plan.get('exclude',[])
        def excluded(p,root):return excluded_path(p,root,patterns)
        seen=set()
        vault_dir=self.root/'password-vault'
        def blocked_location(p):
            if p.parent==vault_dir and is_vault_file(p):
                return any(inside(p,x) for x in exclusions[1:])
            return any(inside(p,x) for x in exclusions)
        for source in plan['sources']:
            if cancelled():return
            original=Path(source).expanduser()
            if is_link(original):report('略過捷徑或無法讀取來源：'+str(original));continue
            root=original.resolve()
            if not root.exists(): report('找不到來源：'+str(root)); continue
            if blocked_location(root): report('略過備份/中轉目錄：'+str(root)); continue
            if excluded(root,root):continue
            label=source_label(root)
            def candidates():
                if root.is_file(): yield root; return
                def error(e): report('無法讀取：'+str(e))
                for base,dirs,files in os.walk(root,onerror=error,followlinks=False):
                    if cancelled(): return
                    dirs[:]=sorted(d for d in dirs if not is_link(Path(base)/d) and not any(inside(Path(base)/d,x) for x in exclusions) and not excluded(Path(base)/d,root) and (not plan.get('skip_cache',True) or d.lower() not in SKIP))
                    for f in sorted(files):
                        if cancelled():return
                        yield Path(base)/f
            for p in candidates():
                if cancelled(): return
                try:
                    if is_link(p) or blocked_location(p) or excluded(p,root): continue
                    if is_plain_password_export(p):
                        report('安全略過明文密碼或 Chrome 登入資料，請使用加密密碼備份功能：'+str(p));continue
                    key=os.path.normcase(str(p.resolve()))
                    if key in seen: continue
                    seen.add(key)
                    st=p.stat()
                    if not p.is_file(): continue
                    rel=[label]+([p.name] if root.is_file() else list(p.relative_to(root).parts))
                    rel=[safe_component(n) for n in rel]
                    yield p,st,rel
                except OSError as e: report('略過：'+str(e))
    def backup(self,plan,rescue=False):
        if not plan['sources']: raise ValueError('請先設定來源')
        cap=int(plan['limit_mb'])*MB
        roots=[]
        for x in plan['sources']:
            try:
                selected=Path(x).expanduser();roots.append((selected,selected.resolve()))
            except (OSError,ValueError):continue
        rate=self.metric('wire_rate')
        batch_target=adaptive_batch(int(self.settings().get('share_mb',300))*MB,rate,BATCH)
        if cap<8*MB: raise ValueError('本機暫存上限至少 8 MB')
        packed=0; skipped=0; errors=0; batch_id=None; entries=[]; total=0; z=None; tmp=None
        with dbopen(self.db) as c:
            # orphaned unpublished package is only an app-generated redundant copy.
            known={r['id'] for r in c.execute('SELECT id FROM packages')}
            for f in self.stage.glob('*.partial'): f.unlink(missing_ok=True)
            for f in self.stage.glob('*.relay'):
                if f.stem not in known: f.unlink(missing_ok=True)
            used=c.execute("SELECT COALESCE(SUM(size+CASE WHEN wire_sha IS NOT NULL AND wire_sha!=sha THEN COALESCE(wire_size,0) ELSE 0 END),0) FROM packages WHERE plan=? AND status!='acked'",(plan['id'],)).fetchone()[0]
            def flush():
                nonlocal z,tmp,entries,total,used,packed,batch_id
                if z is None: return
                if not entries:
                    z.close(); tmp.unlink(missing_ok=True); z=None; return
                z.writestr('manifest.json',json.dumps({'format':1,'id':batch_id,'plan':plan['id'],'name':plan['name'],'entries':entries},ensure_ascii=False))
                z.close(); z=None
                size=tmp.stat().st_size
                if used+size>cap: tmp.unlink(); raise RuntimeError('計畫暫存已達上限；先傳送並接收')
                with open(tmp,'rb+') as f: os.fsync(f.fileno())
                final=self.stage/(batch_id+'.relay'); sha=hashfile(tmp); os.replace(tmp,final)
                with c:
                    c.execute('INSERT INTO packages(id,plan,size,sha,status,ts) VALUES(?,?,?,?,?,?)',(batch_id,plan['id'],size,sha,'ready',time.time()))
                    for e in entries:
                        c.execute('INSERT OR REPLACE INTO package_parts VALUES(?,?,?,?,?)',(batch_id,e['version'],e['off'],e['size'],e['sha']))
                        c.execute('INSERT INTO progress VALUES(?,?,?) ON CONFLICT(version) DO UPDATE SET offset=max(offset,excluded.offset),completed=max(completed,excluded.completed)',(e['version'],e['off']+e['size'],int(e['off']+e['size']==e['total'])))
                used+=size; packed+=1; self.log(f'已封裝 {size/MB:.1f} MB · {len(entries)} 個片段')
                entries=[]; total=0
            try:
                items=self.scan(plan)
                for p,st,rel in (rescue_order(items) if rescue else items):
                    if self.stop.is_set(): break
                    ver=source_version(plan['id'],p,st)
                    alias=None
                    for selected,canonical in roots:
                        try:
                            candidate=str(selected/p.relative_to(canonical))
                            if candidate!=str(p):alias=candidate
                            break
                        except ValueError:continue
                    r=c.execute('SELECT offset,completed FROM progress WHERE version=?',(ver,)).fetchone()
                    if r and r['completed']: skipped+=1; continue
                    off=r['offset'] if r else 0
                    try:
                        with open(p,'rb') as f:
                            f.seek(off)
                            while off<st.st_size or (st.st_size==0 and off==0):
                                if self.stop.is_set(): break
                                remaining=cap-used
                                # reserve manifest/ZIP overhead and keep packages small even with huge files.
                                if remaining<5*MB:
                                    flush(); remaining=cap-used
                                    if remaining<5*MB: self.log('暫存額度已滿；接收後再繼續'); return
                                n=min(CHUNK,st.st_size-off)
                                if z is not None and (total+n>min(batch_target,remaining-1*MB) or len(entries)>=1200):
                                    flush(); remaining=cap-used
                                    if remaining<5*MB: self.log('暫存額度已滿；接收後再繼續'); return
                                if shutil.disk_usage(self.root).free<max(16*MB,n+8*MB): flush(); self.log('本機磁碟空間不足，安全停止'); return
                                data=f.read(n)
                                after=p.stat()
                                if len(data)!=n or after.st_size!=st.st_size or after.st_mtime_ns!=st.st_mtime_ns: raise OSError('檔案備份時變更，下次重試')
                                if z is None:
                                    batch_id=uuid.uuid4().hex; tmp=self.stage/(batch_id+'.partial'); z=zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=1)
                                entry={'version':ver,'path':rel,'source':str(p),'source_alias':alias,'total':st.st_size,'mtime':st.st_mtime_ns,'off':off,'size':n,'sha':digest(data),'member':str(len(entries))}
                                z.writestr(entry['member'],data,compress_type=zipfile.ZIP_STORED if p.suffix.lower() in COMPRESSED else zipfile.ZIP_DEFLATED,compresslevel=1 if rate>=2*MB or not rate else 3); entries.append(entry); total+=n; off+=n
                                if st.st_size==0: break
                    except OSError as e: errors+=1; self.log('稍後重試 '+str(p)+': '+str(e))
                flush()
            finally:
                if z is not None: z.close(); tmp.unlink(missing_ok=True)
        self.log(f'掃描完成：新封裝 {packed} 批，未修改 {skipped} 個，錯誤 {errors} 個')
        return errors
    def _wire(self,c,row,source):
        """Keep the complete local package until ACK; refs only for previously acknowledged content."""
        pid=row['id'];wire=self.stage/(pid+'.wire')
        if row['force_full']:return source,row['sha'],row['size']
        if wire.exists():
            checksum=hashfile(wire)
            if row['wire_sha'] and checksum!=row['wire_sha']:raise IOError('本機去重封包校驗失敗')
            return wire,checksum,wire.stat().st_size
        if row['wire_sha'] and row['wire_sha']!=row['sha']:
            raise IOError('去重封包暫存遺失；保留本機完整封包，請檢查接收端')
        if shutil.disk_usage(self.root).free<64*MB:return source,row['sha'],row['size']
        configured=next((p for p in self.settings()['plans'] if p['id']==row['plan']),None)
        if configured:
            usage=c.execute("SELECT COALESCE(SUM(size+CASE WHEN wire_sha IS NOT NULL AND wire_sha!=sha THEN COALESCE(wire_size,0) ELSE 0 END),0) FROM packages WHERE plan=? AND status!='acked'",(row['plan'],)).fetchone()[0]
            if usage+row['size']>configured['limit_mb']*MB:return source,row['sha'],row['size']
        with zipfile.ZipFile(source) as z:
            manifest=json.loads(z.read('manifest.json'));refs=set();saved=0
            for e in manifest['entries']:
                if e['size'] and c.execute("SELECT 1 FROM package_parts p JOIN packages k ON k.id=p.package WHERE p.sha=? AND p.size=? AND k.status='acked' LIMIT 1",(e['sha'],e['size'])).fetchone():
                    refs.add(e['member']);saved+=e['size']
            if saved<256*1024:return source,row['sha'],row['size']
            if hashfile(source)!=row['sha']:raise IOError('本機完整封包校驗不符')
            tmp=wire.with_suffix('.wire.partial')
            try:
                with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as out:
                    manifest['format']=2
                    for e in manifest['entries']:
                        if e['member'] in refs:e['ref']=True
                        else:out.writestr(e['member'],z.read(e['member']))
                    out.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False))
                if tmp.stat().st_size>=row['size']:return source,row['sha'],row['size']
                os.replace(tmp,wire)
            finally:tmp.unlink(missing_ok=True)
        return wire,hashfile(wire),wire.stat().st_size
    def transport(self,selected=None):
        s=self.settings()
        if not s['share']:raise ValueError('請先設定共用碟')
        ensure_share(s);rd=relay_dir(s['share']);rd.mkdir(parents=True,exist_ok=True)
        cap=int(s['share_mb'])*MB
        with dbopen(self.db) as c:
            for r in c.execute("SELECT * FROM packages WHERE status!='acked'").fetchall():
                ack=rd/(r['id']+'.ack')
                if ack.is_file():
                    try:
                        if json.loads(ack.read_text())['sha']!=(r['wire_sha'] or r['sha']):continue
                        with c:c.execute("UPDATE packages SET status='acked' WHERE id=?",(r['id'],))
                        (self.stage/(r['id']+'.relay')).unlink(missing_ok=True)
                        (self.stage/(r['id']+'.wire')).unlink(missing_ok=True)
                        ack.unlink(missing_ok=True);(rd/(r['id']+'.nack')).unlink(missing_ok=True)
                        self.log('新電腦已驗證接收：'+r['id'][:8])
                    except (OSError,ValueError,KeyError) as e:self.log('回執處理失敗：'+str(e))
            for r in c.execute("SELECT id FROM packages WHERE status='acked'").fetchall():
                (self.stage/(r['id']+'.relay')).unlink(missing_ok=True)
                (self.stage/(r['id']+'.wire')).unlink(missing_ok=True)
                (rd/(r['id']+'.ack')).unlink(missing_ok=True)
            priorities={p['id']:int(p.get('priority',3)) for p in s['plans']}
            rows=sorted(c.execute("SELECT * FROM packages WHERE status!='acked'").fetchall(),key=lambda r:(priorities.get(r['plan'],99),r['ts']))
            for r in rows:
                if self.stop.is_set():break
                if selected is not None and r['plan'] not in selected:continue
                pid=r['id'];target=rd/(pid+'.relay');partial=rd/(pid+'.uploading');nack=rd/(pid+'.nack');source=self.stage/(pid+'.relay')
                try:
                    partial.unlink(missing_ok=True)
                    if not source.exists():self.log('本機封包遺失：'+pid);continue
                    if target.exists():
                        if not nack.exists():continue
                        remote_sha=hashfile(target);expected=r['wire_sha'] or r['sha']
                        # A rejected thin package or a corrupted remote copy may be replaced with
                        # the locally verified complete package. Never discard the only full copy.
                        if remote_sha==r['sha'] and expected==r['sha']:continue
                        if hashfile(source)!=r['sha']:continue
                        if remote_sha==expected and expected!=r['sha'] or remote_sha!=expected:
                            # Set full fallback BEFORE removing rejected remote version, but don't
                            # change expected ACK until publication of the replacement is attempted.
                            with c:c.execute("UPDATE packages SET force_full=1 WHERE id=?",(pid,))
                            target.unlink();nack.unlink(missing_ok=True)
                            (self.stage/(pid+'.wire')).unlink(missing_ok=True)
                            r=c.execute('SELECT * FROM packages WHERE id=?',(pid,)).fetchone()
                    wire,checksum,wire_size=self._wire(c,r,source)
                    occupied=sum(f.stat().st_size for f in rd.iterdir() if f.is_file())
                    if occupied+wire_size+4096>cap or shutil.disk_usage(rd).free<wire_size+4096:
                        self.log('中轉空間不足；請在新電腦接收後再傳');break
                    # Store the expected wire digest before making the package visible.
                    with c:c.execute('UPDATE packages SET wire_sha=?,wire_size=? WHERE id=?',(checksum,wire_size,pid))
                    started=time.monotonic()
                    with wire.open('rb') as a,partial.open('wb') as b:
                        while True:
                            if self.stop.is_set():raise InterruptedError('使用者暫停傳送')
                            block=a.read(1024*1024)
                            if not block:break
                            b.write(block)
                        b.flush();os.fsync(b.fileno())
                    if hashfile(partial)!=checksum:raise IOError('傳送校驗不符')
                    os.replace(partial,target)
                    seconds=max(.001,time.monotonic()-started);rate=wire_size/seconds
                    with c:
                        c.execute("UPDATE packages SET status='sent' WHERE id=?",(pid,))
                        old=c.execute("SELECT value FROM metrics WHERE key='wire_rate'").fetchone()
                        ema=rate if not old else old['value']*.7+rate*.3
                        c.execute("INSERT OR REPLACE INTO metrics VALUES('wire_rate',?)",(ema,))
                        c.execute("INSERT INTO metrics VALUES('wire_bytes',?) ON CONFLICT(key) DO UPDATE SET value=value+excluded.value",(wire_size,))
                        c.execute("INSERT INTO metrics VALUES('dedup_saved',?) ON CONFLICT(key) DO UPDATE SET value=value+excluded.value",(max(0,r['size']-wire_size),))
                    self.log('已送出 '+pid[:8]+f' · {wire_size/MB:.1f} MB'+(f' · 去重節省 {(r["size"]-wire_size)/MB:.1f} MB' if wire_size<r['size'] else ''))
                except (OSError,ValueError,zipfile.BadZipFile) as e:
                    try:partial.unlink(missing_ok=True)
                    except OSError:self.log('網路未連線，重新連線時會清理本封包的未完成暫存')
                    self.log('共用碟傳送暫停，保留本機封包，可重新連線後重試：'+str(e));break
    def receive(self):
        s=self.settings()
        if not s['share'] or not s['destination']: raise ValueError('請設定共用碟及還原目錄')
        ensure_share(s)
        rd=relay_dir(s['share']); dest=Path(s['destination']).resolve()
        if inside(dest,rd) or inside(rd,dest): raise ValueError('還原目錄不可與中轉目錄重疊')
        dest.mkdir(parents=True,exist_ok=True); incoming=dest/'.relay-incoming'; incoming.mkdir(exist_ok=True)
        if not rd.exists(): self.log('中轉站尚未建立'); return
        with dbopen(self.db) as c:
            for package in sorted(rd.glob('*.relay')):
                if self.stop.is_set(): break
                if not re.fullmatch('[a-f0-9]{32}',package.stem): continue
                committed=False
                try:
                    sha=hashfile(package); r=c.execute('SELECT sha FROM received WHERE id=?',(package.stem,)).fetchone()
                    if r and r['sha']!=sha: raise ValueError('封包 ID 衝突')
                    if not r:
                        with zipfile.ZipFile(package) as z:
                            if z.getinfo('manifest.json').file_size>4*MB: raise ValueError('清單過大')
                            m=json.loads(z.read('manifest.json'))
                            if m['format'] not in (1,2) or m['id']!=package.stem or not re.fullmatch('[a-f0-9]{32}',m['plan']): raise ValueError('無效封包')
                            for e in m['entries']:
                                self._receive_entry(c,z,e,m,dest,incoming)
                        with c: c.execute('INSERT INTO received VALUES(?,?)',(package.stem,sha))
                    committed=True
                    atomic_json(rd/(package.stem+'.ack'),{'sha':sha})
                    package.unlink(); self.log('已接收並釋放中轉空間：'+package.stem[:8])
                except Exception as e:
                    self.log('接收失敗，保留封包：'+str(e))
                    if not committed:
                        try: atomic_json(rd/(package.stem+'.nack'),{'sha':hashfile(package)})
                        except OSError: pass
    def _receive_entry(self,c,z,e,m,dest,incoming):
        v=e['version']; off=e['off']; n=e['size']; total=e['total']
        if not re.fullmatch('[a-f0-9]{64}',v) or not all(type(x)==int for x in (off,n,total)) or not (0<=off<=total and 0<=n<=CHUNK and off+n<=total) or off%CHUNK or (n!=CHUNK and off+n!=total): raise ValueError('片段範圍錯誤')
        if not isinstance(e['path'],list) or len(e['path'])>100 or not e['path']: raise ValueError('路徑錯誤')
        rel=Path(safe_component(m['name'])+'_'+m['plan'][:8],*[safe_component(p) for p in e['path']])
        original=e.get('source')
        rules=self.settings().get('restore_mappings',[])
        mapped=mapped_path(original,rules) or mapped_path(e.get('source_alias'),rules)
        if mapped:rel=Path(*[safe_component(x) for x in mapped])
        target=dest/rel
        if not inside(target,dest): raise ValueError('不安全路徑')
        if e.get('ref') is True:
            if m['format']!=2:raise ValueError('不支援的引用封包')
            data=self._reference_bytes(c,e['sha'],n,dest,incoming)
        else:
            info=z.getinfo(e['member'])
            if info.file_size!=n:raise ValueError('片段長度不符')
            data=z.read(info)
        if digest(data)!=e['sha']: raise ValueError('片段校驗失敗')
        with c: c.execute('INSERT OR IGNORE INTO versions(version,total,rel,mtime,source) VALUES(?,?,?,?,?)',(v,total,str(rel),e['mtime'],original))
        state=c.execute('SELECT * FROM versions WHERE version=?',(v,)).fetchone()
        if state['total']!=total or (state['source'] and state['source']!=original) or (not state['source'] and not mapped and Path(state['rel']).parts[1:]!=rel.parts[1:]): raise ValueError('版本資料不一致')
        rel=Path(state['rel']); target=dest/rel
        if not inside(target,dest): raise ValueError('不安全路徑')
        if state['done']: return
        part=incoming/(v+'.part')
        if is_link(incoming) or (part.exists() and is_link(part)): raise ValueError('不安全的暫存路徑')
        # Recover an interrupted final rename only after verifying all previously stored parts.
        if state['final'] and Path(state['final']).exists() and not part.exists():
            final=Path(state['final'])
            if not inside(final,dest): raise ValueError('還原目的地已變更')
            self._verify(c,v,final,total)
            with c: c.execute('UPDATE versions SET done=1 WHERE version=?',(v,))
            return
        with open(part,'r+b' if part.exists() else 'w+b') as f:
            f.seek(off); f.write(data); f.flush(); os.fsync(f.fileno())
        with c: c.execute('INSERT OR REPLACE INTO parts VALUES(?,?,?,?)',(v,off,n,e['sha']))
        chunks=c.execute('SELECT * FROM parts WHERE version=? ORDER BY off',(v,)).fetchall()
        pos=0
        for ch in chunks:
            if ch['off']!=pos: return
            pos+=ch['size']
        if pos!=total: return
        self._verify(c,v,part,total)
        target.parent.mkdir(parents=True,exist_ok=True)
        # Keep earlier versions; never overwrite a user file.
        final=target
        if final.exists(): final=target.with_name(target.stem+'~'+v[:8]+target.suffix)
        while final.exists(): final=target.with_name(target.stem+'~'+uuid.uuid4().hex[:8]+target.suffix)
        with c: c.execute('UPDATE versions SET final=? WHERE version=?',(str(final),v))
        if os.name=='nt': os.rename(part,final)
        else: os.link(part,final); part.unlink()
        try: os.utime(final,ns=(e['mtime'],e['mtime']))
        except OSError: pass
        with c: c.execute('UPDATE versions SET done=1 WHERE version=?',(v,))
        self.log('已驗證還原：'+str(rel))
    def _reference_bytes(self,c,sha,size,dest,incoming):
        for row in c.execute('SELECT p.version,p.off,v.final,v.done FROM parts p JOIN versions v ON p.version=v.version WHERE p.sha=? AND p.size=? LIMIT 100',(sha,size)):
            candidate=Path(row['final']) if row['done'] and row['final'] else incoming/(row['version']+'.part')
            if not inside(candidate,dest) or is_link(candidate):continue
            try:
                with candidate.open('rb') as f:f.seek(row['off']);data=f.read(size)
                if len(data)==size and digest(data)==sha:return data
            except OSError:continue
        raise IOError('接收端缺少已驗證的相同內容，請舊機重傳完整封包')
    def _verify(self,c,v,p,total):
        if p.stat().st_size!=total: raise IOError('還原檔案大小不符')
        pos=0;count=0
        with open(p,'rb') as f:
            for r in c.execute('SELECT * FROM parts WHERE version=? ORDER BY off',(v,)):
                if r['off']!=pos:raise IOError('還原片段清單不連續')
                f.seek(r['off'])
                if digest(f.read(r['size']))!=r['sha']:raise IOError('還原檔案校驗失敗')
                pos+=r['size'];count+=1
        if pos!=total or not count:raise IOError('還原片段清單不完整')
