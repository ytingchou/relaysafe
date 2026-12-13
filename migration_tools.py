"""P0/P1 migration primitives; no third-party service or credentials."""
import os, ctypes, time, ntpath, posixpath, re, fnmatch
from pathlib import Path, PureWindowsPath
MB=1_000_000
DOCS={'.docx','.doc','.xlsx','.xls','.pptx','.ppt','.pdf','.txt','.md','.json','.yaml','.yml','.csv','.sql','.py','.go','.java','.ts','.js','.pas','.xml','.ini','.toml'}
COMPRESSED={'.zip','.7z','.rar','.gz','.bz2','.xz','.jpg','.jpeg','.png','.webp','.mp4','.mov','.mp3','.mkv','.pdf','.docx','.xlsx','.pptx','.rspw'}

def source_version(plan_id,path,st):
    import json,hashlib
    return hashlib.sha256(json.dumps([plan_id,str(path),st.st_size,st.st_mtime_ns],ensure_ascii=False).encode()).hexdigest()
def excluded_path(p,root,patterns):
    rel=p.relative_to(root).as_posix() if p!=root else p.name
    absolute=p.as_posix()
    for raw in patterns:
        raw=str(raw).strip().replace('\\','/').rstrip('/')
        if not raw:continue
        match=absolute if Path(raw).is_absolute() else rel if '/' in raw else p.name
        if os.name=='nt':match,raw=match.casefold(),raw.casefold()
        if fnmatch.fnmatchcase(match,raw):return True
    return False
def rescue_order(items,window=512):
    """Bounded lookahead; priority favors documents, small/recent files, not total-drive scanning."""
    batch=[]
    def key(x):
        p,st,_=x
        return (0 if p.suffix.lower() in DOCS else 1,0 if st.st_size<=8*MB else 1,-st.st_mtime_ns,st.st_size)
    for item in items:
        batch.append(item)
        if len(batch)>=window:
            yield from sorted(batch,key=key);batch=[]
    yield from sorted(batch,key=key)
def power_status():
    if os.name!='nt':return {'available':False,'ac':None,'percent':None,'low':False,'critical':False}
    class SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_=[('ACLineStatus',ctypes.c_ubyte),('BatteryFlag',ctypes.c_ubyte),('BatteryLifePercent',ctypes.c_ubyte),('SystemStatusFlag',ctypes.c_ubyte),('BatteryLifeTime',ctypes.c_ulong),('BatteryFullLifeTime',ctypes.c_ulong)]
    try:
        s=SYSTEM_POWER_STATUS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):raise OSError('power status unavailable')
        percent=s.BatteryLifePercent if s.BatteryLifePercent<=100 and not (s.BatteryFlag&128) else None
        ac={0:False,1:True}.get(s.ACLineStatus)
        return {'available':True,'ac':ac,'percent':percent,'low':ac is False and percent is not None and percent<=20,'critical':ac is False and percent is not None and percent<=5}
    except (OSError,AttributeError):return {'available':False,'ac':None,'percent':None,'low':False,'critical':False}
def adaptive_batch(cap,rate=0,maximum=48*MB):
    # Aim for a roughly 20-second wire batch at measured throughput. Keep packaging within relay quota.
    target=32*MB if not rate or rate<=0 else int(rate*20)
    return min(maximum,max(5*MB,cap-1*MB),max(8*MB,target))
def validate_mappings(rules):
    if not isinstance(rules,list) or len(rules)>100:raise ValueError('路徑對應最多 100 條')
    for r in rules:
        if not isinstance(r,dict) or not isinstance(r.get('from'),str) or not isinstance(r.get('to'),str):raise ValueError('對應格式錯誤')
        src=r['from'];dest=r['to'].replace('\\','/')
        if not (ntpath.isabs(src) and ntpath.splitdrive(src)[0] or posixpath.isabs(src)):raise ValueError('來源對應必須為完整路徑')
        if not dest or posixpath.isabs(dest) or ntpath.splitdrive(dest)[0] or any(x in ('','.', '..') for x in dest.split('/')) or any(re.search(r'[<>:"|?*\x00-\x1f]',x) for x in dest.split('/')) or dest.split('/')[0].rstrip(' .').casefold()=='.relay-incoming':
            raise ValueError('目標必須為還原根目錄內安全的相對資料夾')
    return rules
def mapped_path(original,rules):
    if not original or not isinstance(original,str):return None
    selected=None
    for r in validate_mappings(rules):
        src=r['from'];module=ntpath if ntpath.splitdrive(original)[0] else posixpath
        try:
            prefix=module.normcase(module.normpath(src));full=module.normcase(module.normpath(original))
            if module.commonpath([prefix,full])!=prefix:continue
            tail=module.relpath(original,src)
            parts=[x for x in re.split(r'[/\\]',tail) if x not in ('','.')]
            if not parts or any(x=='..' for x in parts):continue # source specifies directory prefix
            if selected is None or len(prefix)>selected[0]:selected=(len(prefix),r['to'].replace('\\','/').split('/')+parts)
        except (ValueError,OSError):continue
    return selected[1] if selected else None
