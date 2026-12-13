"""Portable backup plans, no connection credentials or ledger state."""
import uuid
from pathlib import Path
PUBLIC_FIELDS=('name','sources','limit_mb','priority','frequency','auto_send','skip_cache','exclude')
def export_plans(settings):
    plans=[];skipped=0
    for p in settings.get('plans',[]):
        if p.get('kind')=='chrome_password_vault':skipped+=1;continue
        # Exclude explicitly encrypted credential artifacts from portable configuration.
        q={k:p[k] for k in PUBLIC_FIELDS if k in p}
        q['sources']=[s for s in q['sources'] if Path(s).suffix.lower()!='.rspw']
        if not q['sources']:skipped+=1;continue
        plans.append(q)
    return {'format':'RelaySafe-plan-profile','version':1,'plans':plans,'omitted_sensitive_plans':skipped}
def inspect_profile(data):
    if not isinstance(data,dict) or data.get('format')!='RelaySafe-plan-profile' or data.get('version')!=1 or not isinstance(data.get('plans'),list) or len(data['plans'])>100:raise ValueError('無效或不支援的 RelaySafe 計畫匯出格式')
    plans=[]
    for p in data['plans']:
        if not isinstance(p,dict):raise ValueError('計畫格式錯誤')
        q={k:p[k] for k in PUBLIC_FIELDS if k in p}
        name=q.get('name')
        if not isinstance(name,str) or not name.strip() or len(name)>200:raise ValueError('計畫名稱錯誤')
        src=q.get('sources')
        if not isinstance(src,list) or not 1<=len(src)<=1000 or not all(isinstance(x,str) and 0<len(x)<=32767 and Path(x).expanduser().is_absolute() and Path(x).suffix.lower()!='.rspw' for x in src):raise ValueError('來源路徑無效或含加密密碼封包')
        rules=q.get('exclude',[])
        if not isinstance(rules,list) or len(rules)>100 or not all(isinstance(x,str) and 0<len(x.strip())<=500 for x in rules):raise ValueError('排除規則無效')
        lim=q.get('limit_mb');prio=q.get('priority');freq=q.get('frequency','manual')
        if type(lim)!=int or not 8<=lim<=10000000 or type(prio)!=int or not 1<=prio<=5 or freq not in ('manual','hourly','daily','weekly'):raise ValueError('容量、優先度或備份頻率無效')
        plans.append({'name':name.strip(),'sources':list(dict.fromkeys(src)),'limit_mb':lim,'priority':prio,'frequency':freq,'auto_send':bool(q.get('auto_send',False)),'skip_cache':bool(q.get('skip_cache',True)),'exclude':rules})
    return plans
def merge_profile(settings,data,selected=None,keep_schedule=False):
    plans=inspect_profile(data)
    if not isinstance(selected,list) or not all(type(i)==int and 0<=i<len(plans) for i in selected):raise ValueError('請選取欲匯入的計畫')
    if not selected:raise ValueError('至少選取一項計畫')
    existing=settings['plans'];added=[]
    for i in sorted(set(selected)):
        q=plans[i];name=q['name'];n=2
        while any(p['name']==name for p in existing):name=q['name']+'（'+str(n)+'）';n+=1
        q.update(id=uuid.uuid4().hex,name=name,frequency=q['frequency'] if keep_schedule else 'manual',auto_send=False)
        existing.append(q);added.append(name)
    return added
