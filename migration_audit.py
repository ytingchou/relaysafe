"""Bounded explicit inventory and verified-restore reports. Local reports, no source deletion."""
import time, json, uuid
from pathlib import Path
from engine import dbopen,inside,SKIP,atomic_json,digest
from migration_tools import source_version,excluded_path

def sender_report(engine,plan,max_files=100000,seconds=30):
    deadline=time.monotonic()+seconds;warnings=[];rows=[];summary={}
    stop=lambda:engine.stop.is_set() or len(rows)>=max_files or time.monotonic()>=deadline
    with dbopen(engine.db) as c:
        for p,st,_ in engine.scan(plan,cancel=stop,report=lambda m:warnings.append(m) if len(warnings)<100 else None):
            v=source_version(plan['id'],p,st)
            progress=c.execute('SELECT offset,completed FROM progress WHERE version=?',(v,)).fetchone()
            chunks=c.execute('SELECT pp.off,pp.size,pp.sha,k.status FROM package_parts pp JOIN packages k ON k.id=pp.package WHERE pp.version=? ORDER BY pp.off',(v,)).fetchall()
            status='not_backed_up'
            if progress:
                if not chunks:status='legacy_unconfirmed'
                elif not progress['completed']:status='partial'
                else:
                    pos=0;all_acked=True
                    for part in chunks:
                        if part['off']!=pos:all_acked=False;break
                        pos+=part['size']
                        all_acked=all_acked and part['status']=='acked'
                    status='awaiting_ack'
                    if all_acked and pos==st.st_size:
                        # Explicit audit re-reads source bytes and compares with hashes of the
                        # acknowledged segments; same size/mtime alone cannot prove equivalence.
                        status='acknowledged'
                        try:
                            with p.open('rb') as f:
                                for part in chunks:
                                    if stop():status='unverified';break
                                    f.seek(part['off']);data=f.read(part['size'])
                                    if len(data)!=part['size'] or digest(data)!=part['sha']:
                                        status='source_changed';break
                            after=p.stat()
                            if after.st_size!=st.st_size or after.st_mtime_ns!=st.st_mtime_ns:status='source_changed'
                        except OSError:status='unverified'
            summary.setdefault(status,{'files':0,'bytes':0});summary[status]['files']+=1;summary[status]['bytes']+=st.st_size
            rows.append({'path':str(p),'bytes':st.st_size,'modified':st.st_mtime,'status':status})
            if stop():break
    report={'role':'sender','plan':plan['name'],'at':time.time(),'partial':stop(),'warnings':warnings,'summary':summary,'items':rows}
    return report
def receiver_report(engine,max_files=100000,seconds=45):
    dest=Path(engine.settings()['destination']).resolve();deadline=time.monotonic()+seconds
    rows=[];summary={};warnings=[]
    stop=lambda:engine.stop.is_set() or len(rows)>=max_files or time.monotonic()>=deadline
    with dbopen(engine.db) as c:
        for row in c.execute('SELECT * FROM versions ORDER BY rel'):
            if stop():break
            status='partial'
            if row['done']:
                try:
                    p=Path(row['final'])
                    if not inside(p,dest):raise ValueError('還原路徑已移出目的地')
                    if not p.is_file():status='missing'
                    else:engine._verify(c,row['version'],p,row['total']);status='verified'
                except (OSError,ValueError):status='mismatch'
            summary.setdefault(status,{'files':0,'bytes':0});summary[status]['files']+=1;summary[status]['bytes']+=row['total']
            rows.append({'path':row['final'] or row['rel'],'bytes':row['total'],'status':status})
    return {'role':'receiver','at':time.time(),'partial':stop(),'warnings':warnings,'summary':summary,'items':rows}
def save_report(engine,report):
    d=engine.root/'reports';d.mkdir(exist_ok=True)
    p=d/('migration-audit-'+uuid.uuid4().hex[:12]+'.json')
    atomic_json(p,report)
    return str(p)
def covered(path,plan):
    for src in plan.get('sources',[]):
        try:
            root=Path(src).expanduser().resolve()
            if not inside(path,root):continue
            rel=path.relative_to(root)
            candidates=[root]+[root.joinpath(*rel.parts[:i]) for i in range(1,len(rel.parts)+1)]
            if any(excluded_path(x,root,plan.get('exclude',[])) for x in candidates):continue
            # Engine skips cache child directories, but allows explicit source roots.
            if plan.get('skip_cache',True) and any(x.lower() in SKIP for x in rel.parts[:-1]):continue
            return True
        except (ValueError,OSError):continue
    return False
def find_uncovered(engine,scope,days=30,max_files=100000,seconds=20):
    p=Path(scope)
    if not p.is_absolute() or not p.is_dir():raise ValueError('請指定有效的本機資料夾完整路徑')
    if type(days)!=int or not 1<=days<=3650:raise ValueError('日期範圍必須為 1 至 3650 天')
    deadline=time.monotonic()+seconds;cutoff=time.time()-days*86400;count=0;hits=[];warnings=[];plans=engine.settings()['plans']
    stop=lambda:engine.stop.is_set() or count>=max_files or time.monotonic()>=deadline
    for path,st,_ in engine.scan({'sources':[str(p)],'skip_cache':True,'exclude':[]},cancel=stop,report=lambda m:warnings.append(m) if len(warnings)<20 else None):
        count+=1
        if st.st_mtime>=cutoff and not any(covered(path,plan) for plan in plans):
            hits.append({'path':str(path),'bytes':st.st_size,'modified':st.st_mtime})
        if stop():break
    hits.sort(key=lambda x:x['modified'],reverse=True)
    return {'scanned':count,'uncovered':len(hits),'items':hits[:200],'partial':stop(),'warnings':warnings,'days':days}
