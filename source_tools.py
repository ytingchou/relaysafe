"""Source selection helpers. All discovery is read-only, opt-in, and local."""
import os, json, html, subprocess, ctypes, time
from pathlib import Path
from engine import inside,is_link
QUICK_ACCESS_FILE='f01b4d95cf55d32a.automaticDestinations-ms'

def system_sources(local=None,roaming=None):
    """List bookmark files across existing Chrome profiles, plus Explorer Quick Access cache."""
    local=Path(local) if local else Path(os.environ['LOCALAPPDATA']) if os.environ.get('LOCALAPPDATA') else None
    roaming=Path(roaming) if roaming else Path(os.environ['APPDATA']) if os.environ.get('APPDATA') else None
    result=[]
    if local:
        root=local/'Google'/'Chrome'/'User Data'
        if root.is_dir():
            try:
                profiles=sorted(root.iterdir(),key=lambda p:p.name.casefold())
                for p in profiles:
                    if p.is_dir() and not is_link(p) and (p/'Bookmarks').is_file() and not is_link(p/'Bookmarks'):
                        result.append({'kind':'chrome','label':'Chrome 書籤 · '+p.name,'path':str(p/'Bookmarks')})
            except OSError: pass
    if roaming:
        p=roaming/'Microsoft'/'Windows'/'Recent'/'AutomaticDestinations'/QUICK_ACCESS_FILE
        if p.is_file() and not is_link(p):
            result.append({'kind':'quick_access','label':'Windows Quick Access（釘選／最近項目快取）','path':str(p)})
    return result

def roots():
    if os.name=='nt':
        mask=ctypes.windll.kernel32.GetLogicalDrives()
        return [{'name':chr(65+i)+':','path':chr(65+i)+':\\','directory':True} for i in range(26) if mask&(1<<i)]
    return [{'name':'Home','path':str(Path.home()),'directory':True},{'name':'/','path':'/','directory':True}]

def listing(path='',offset=0,query=''):
    if not path: return {'items':roots(),'more':False,'next':0}
    p=Path(path)
    if not p.is_absolute() or not p.is_dir() or is_link(p): raise ValueError('請選擇可讀取的實體資料夾（不展開捷徑或 junction）')
    if not isinstance(offset,int) or offset<0: raise ValueError('無效頁碼')
    q=str(query).casefold().strip();items=[]
    with os.scandir(p) as entries:
        for e in entries:
            if q and q not in e.name.casefold():continue
            try:
                ep=Path(e.path)
                if is_link(ep):continue
                directory=e.is_dir(follow_symlinks=False)
                if not directory and not e.is_file(follow_symlinks=False):continue
                items.append({'name':e.name,'path':str(ep),'directory':directory})
            except OSError:continue
    items.sort(key=lambda x:(not x['directory'],x['name'].casefold()))
    batch=items[offset:offset+200]
    return {'items':batch,'more':offset+len(batch)<len(items),'next':offset+len(batch)}

def native_paths(mode):
    if os.name!='nt': return []
    scripts={
      'files':r"""
Add-Type -AssemblyName System.Windows.Forms
$d=New-Object System.Windows.Forms.OpenFileDialog
$d.Multiselect=$true
$d.CheckFileExists=$true
$d.Title='RelaySafe - Select files'
if($d.ShowDialog() -eq 'OK') { @($d.FileNames) | ConvertTo-Json -Compress }
""",
      'drop':r"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$f=New-Object Windows.Forms.Form
$f.Text='RelaySafe - Drop files and folders'
$f.Size=New-Object Drawing.Size(530,260)
$f.StartPosition='CenterScreen'
$f.TopMost=$true
$f.AllowDrop=$true
$l=New-Object Windows.Forms.Label
$l.Text='Drag files and folders here from File Explorer. Close to cancel.'
$l.TextAlign='MiddleCenter'
$l.Dock='Fill'
$l.Font=New-Object Drawing.Font('Segoe UI',14)
$f.Controls.Add($l)
$l.AllowDrop=$true
$enter={param($sender,$e) if($e.Data.GetDataPresent([Windows.Forms.DataFormats]::FileDrop)){$e.Effect=[Windows.Forms.DragDropEffects]::Copy}}
$drop={param($sender,$e) $f.Tag=@($e.Data.GetData([Windows.Forms.DataFormats]::FileDrop));$f.Close()}
$f.Add_DragEnter($enter);$l.Add_DragEnter($enter)
$f.Add_DragDrop($drop);$l.Add_DragDrop($drop)
[void]$f.ShowDialog()
if($f.Tag) { @($f.Tag) | ConvertTo-Json -Compress }
"""}
    if mode not in scripts:raise ValueError('未知選取方式')
    cmd='[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference="Stop";'+scripts[mode]
    cp=subprocess.run(['powershell.exe','-NoProfile','-STA','-Command',cmd],capture_output=True,encoding='utf-8',errors='replace',timeout=600)
    if cp.returncode:raise ValueError('Windows 檔案選取失敗：'+cp.stderr.strip()[:400])
    if not cp.stdout.strip():return []
    value=json.loads(cp.stdout)
    return value if isinstance(value,list) else [value]

def overlap(sources,plans,plan_id):
    def normalized(paths):
        return [(str(x),Path(x).expanduser().resolve()) for x in paths]
    result=[]
    for i,(name,p) in enumerate(normalized(sources)):
        for other,q in normalized(sources[:i]):
            if inside(p,q) or inside(q,p):result.append({'source':name,'other':other,'plan':'此計畫'})
        for plan in plans:
            if plan['id']==plan_id:continue
            for other,q in normalized(plan.get('sources',[])):
                if inside(p,q) or inside(q,p):result.append({'source':name,'other':other,'plan':plan['name']})
    return result[:100]

def preview(engine,plan,max_files=100000,seconds=12):
    deadline=time.monotonic()+seconds
    warnings=[];count=0;size=0
    def cancelled():return time.monotonic()>=deadline or count>=max_files
    for p,st,rel in engine.scan(plan,cancel=cancelled,report=lambda m:warnings.append(m) if len(warnings)<20 else None):
        count+=1;size+=st.st_size
        if cancelled():break
    return {'files':count,'bytes':size,'partial':cancelled(),'warnings':warnings,'overlaps':overlap(plan['sources'],engine.settings()['plans'],plan.get('id'))}

def chrome_html(source):
    data=json.loads(Path(source).read_text(encoding='utf-8-sig'))
    roots=data.get('roots')
    if not isinstance(roots,dict):raise ValueError('不是有效的 Chrome 書籤 JSON')
    output=['<!DOCTYPE NETSCAPE-Bookmark-file-1>','<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">','<TITLE>Bookmarks</TITLE>','<H1>Bookmarks</H1>','<DL><p>']
    def emit(node,depth=0):
        if depth>100:raise ValueError('書籤層級過深')
        name=html.escape(str(node.get('name','')),quote=True)
        if node.get('type')=='url' and isinstance(node.get('url'),str):
            output.append('<DT><A HREF="'+html.escape(node['url'],quote=True)+'">'+name+'</A>')
        elif isinstance(node.get('children'),list):
            output.append('<DT><H3>'+name+'</H3>');output.append('<DL><p>')
            for child in node['children']:
                if isinstance(child,dict):emit(child,depth+1)
            output.append('</DL><p>')
    for root in roots.values():
        if isinstance(root,dict):emit(root)
    output.append('</DL><p>')
    return '\n'.join(output)+'\n'
