"""Deterministic, local-only backup recommendations from discovered source paths.

No file contents, recursive scan, external model, or background transmission.
"""
import os
from pathlib import Path
from engine import inside, MB

TEMPLATES={
 'unsaved':('未存檔工作救援','先保留 VS Code 已落盤的未存檔資料；關閉編輯器前請另存重要文件。',1,200,'hourly',True),
 'documents':('重要工作文件','桌面與文件通常是最優先的工作及個人資料。',1,500,'hourly',True),
 'projects':('進行中的開發專案','保留專案、Git 歷史與原始碼；僅略過常見可重建快取。',2,1000,'daily',True),
 'environment':('開發環境設定','VS Code 設定可能含私人配置；請確認內容再加入。',2,150,'daily',False),
 'browser':('瀏覽器書籤','僅推薦 Chrome 各 Profile 書籤，不包含密碼、Cookie。',2,100,'daily',False),
 'quick':('Windows 快速存取','Explorer 原始快取可能含私人路徑及最近項目；跨機還原不保證。',2,100,'daily',False),
 'downloads':('下載與暫存文件','下載資料可能很多，先確認有沒有重要的安裝檔或文件。',3,500,'weekly',False),
 'media':('相片與影片','通常容量較大，建議在緊急文件確認接收後搬移。',5,1000,'weekly',False),
}
ORDER=['unsaved','documents','projects','environment','browser','quick','downloads','media']
def category(item):
    label=item.get('label','')
    if 'SSH' in label:return None
    if item.get('kind')=='chrome' or label.startswith('Chrome 書籤'):return 'browser'
    if item.get('kind')=='quick_access' or 'Quick Access' in label:return 'quick'
    if label.startswith('VS Code 未存檔'):return 'unsaved'
    if label.startswith('VS Code 設定'):return 'environment'
    if label.startswith(('桌面','文件')):return 'documents'
    if label.startswith('D 槽'):return 'projects'
    if label.startswith('下載'):return 'downloads'
    if label.startswith(('相片','影片')):return 'media'
    return None

def recommend(settings,stats,discovered,mode='emergency'):
    if mode not in ('emergency','migration','routine'):raise ValueError('未知備份情境')
    grouped={k:[] for k in ORDER};seen=set()
    for item in discovered:
        k=category(item)
        if not k:continue
        try:
            path=Path(item['path']).expanduser()
            if not path.is_absolute():continue
            key=os.path.normcase(str(path.resolve()))
        except (OSError,ValueError,KeyError):continue
        if key in seen:continue
        # Prevent self-backup and relay/destination recursion. Do not select sensitive sources.
        if any(inside(path,x) for x in [stats.get('root'),settings.get('share'),settings.get('destination')] if x):continue
        seen.add(key)
        covered=[p['name'] for p in settings.get('plans',[]) if any(inside(path,src) for src in p.get('sources',[]))]
        grouped[k].append({'label':item['label'],'path':str(path),'covered_by':covered,
                           'selected':not covered and TEMPLATES[k][-1]})
    existing=settings.get('plans',[])
    pending_by={}
    for package in stats.get('packages',[]):
        if package.get('status')!='acked':
            key=package.get('plan');pending_by[key]=pending_by.get(key,0)+package.get('size',0)
    remaining_reservation=sum(max(0,int(p.get('limit_mb',0))*MB-pending_by.get(p['id'],0)) for p in existing)
    free=int(stats.get('free',0))
    # Leave a margin for the OS, and avoid promising already configured plan capacity.
    budget=max(0,free-max(100*MB,int(free*0.1))-remaining_reservation)
    # Split only the recommended staged bytes, not the total backup data.
    if mode=='migration':
        for e in grouped['downloads']:e['selected']=not e['covered_by']
    active=sum(any(x['selected'] for x in grouped[k]) for k in ORDER)
    per=max(8,int(budget/MB/max(1,active)))
    cards=[]
    for k in ORDER:
        entries=grouped[k]
        if not entries:continue
        title,description,priority,limit,cadence,default=TEMPLATES[k]
        if mode=='emergency':
            priority=1 if k in ('unsaved','documents') else priority
        elif mode=='migration':
            if k in ('browser','quick','environment'):priority=2
        elif mode=='routine':
            cadence='daily' if k!='media' and k!='downloads' else 'weekly'
        limit=min(limit,per)
        cards.append({'key':k,'name':title,'description':description,'priority':priority,'limit_mb':limit,
                      'recommended_frequency':cadence,'sources':entries,'optional':not default})
    return {'mode':mode,'groups':cards,'budget_mb':int(budget/MB),'free_mb':int(free/MB),
            'existing_plans':len(existing),'share_configured':bool(settings.get('share')),
            'discovered':sum(len(c['sources']) for c in cards),
            'uncovered':sum(not x['covered_by'] for c in cards for x in c['sources']),
            'role':settings.get('role','sender')}
