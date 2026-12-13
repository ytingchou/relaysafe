"""Local, deterministic, context-aware usage tips. Actions are navigation only."""
from collections import defaultdict
MB=1_000_000
GUIDE_REVISION=7

def contextual_tips(settings,stats,power=None,audit=None,uncovered=None,events=None):
    power=power or {};events=events or [];s=settings;t=stats
    role=s.get('role','sender');sender=role!='receiver'
    groups={k:[] for k in ('home','plans','relay','migration','settings','activity')}
    def tip(id,title,detail,action,label,pages,warning=False):
        entry={'id':id,'title':title,'detail':detail,'action':action,'label':label,'warning':warning}
        for page in pages:groups[page].append(entry)
    packages=t.get('packages',[])
    ready=[p for p in packages if p.get('status')=='ready']
    waiting=[p for p in packages if p.get('status')=='sent']
    pending=ready+waiting
    sizes=defaultdict(int)
    for p in pending:
        sizes[p.get('plan')]+=p.get('size',0)+(p.get('wire_size') or 0 if p.get('wire_sha') and p.get('wire_sha')!=p.get('sha') else 0)
    if power.get('critical') or power.get('low'):
        tip('power','電量偏低，請優先保護現有封包','依 Windows 回報，本機電池電量偏低。極低電量會要求安全暫停；接上電源後再繼續。','migration','查看電源與遷移狀態',['home','migration','relay'],True)
    if not s.get('share'):
        tip('share','尚未設定公司網路磁碟','兩台電腦需使用同一個公司核准的 SMB 共用位置。建議 UNC 路徑，設定中轉上限後再測試讀寫。','settings','設定共用碟',['home','relay','settings'],True)
    elif s.get('network_only') is False:
        tip('network_mode','目前為本機測試模式','正式搬遷請啟用公司模式，指向映射網路磁碟或 UNC；不用外接儲存裝置。','settings','檢查公司模式',['home','relay','settings'],True)
    recent=next((e['message'] for e in events if any(x in e.get('message','') for x in ('共用碟傳送暫停','共用碟未連線','網路未連線','接收失敗','回執處理失敗','已送出','已接收並釋放'))),None)
    if recent and not any(x in recent for x in ('已送出','已接收並釋放')):
        tip('relay_retry','上次中轉有錯誤','請查看紀錄並確認同一公司網路位置可讀寫。斷線時舊機保留完整封包，重新連線再手動重試。','activity','查看作業紀錄',['home','relay','activity'],True)
    if t.get('free',0)<100*MB:
        tip('disk','本機可用空間偏低','暫存空間小於建議安全餘量，先完成接收回執釋放封包，或使用核准的本機資料位置。','relay','查看中轉狀態',['home','relay','plans'],True)
    if audit and audit.get('role')==role:
        summary=audit.get('summary',{})
        bad=sum(x.get('files',0) for k,x in summary.items() if k not in ('acknowledged','verified'))
        if bad or audit.get('partial') or audit.get('warnings'):
            tip('audit_incomplete','完整性盤點仍需確認',f'本次盤點有 {bad} 個檔案不是已確認狀態，或有部分盤點／讀取警告。請查看報告，不要把已傳送當成已還原。','migration','查看完整性報告',['home','migration','relay'],True)
        else:
            tip('audit_complete','本次盤點範圍已確認','此結果只涵蓋當次已盤點來源；不要視為全電腦無遺漏。可再檢查其他目錄或重新校驗。','migration','查看盤點結果',['home','migration'])
    if sender and uncovered and uncovered.get('uncovered',0):
        tip('uncovered','發現可能遺漏的檔案',f'最近一次偵測找出 {uncovered["uncovered"]} 個未涵蓋項目。請檢查排除規則，再勾選欲建立補救計畫的來源。','migration','查看遺漏檔案',['home','plans','migration'],True)
    if s.get('onboarding_revision')!=GUIDE_REVISION:
        tip('guide_update','新版功能導覽','新手引導包含網路磁碟、加密密碼、計畫移植、路徑對應與完整性驗證；可重開，不會自動修改設定。','guide','開啟新版引導',['home'])
    if sender:
        plans=s.get('plans',[])
        if not plans:
            tip('smart_setup','先建立重要文件備份計畫','智慧推薦依常見本機位置及已涵蓋來源建立 P1–P5 計畫，確認後才儲存。','smart','智慧建立備份',['home','plans'])
        else:
            never=sum(not p.get('last_run') for p in plans)
            if never:tip('not_run','有計畫尚未備份',f'{never} 個計畫尚未執行。先用非重要檔案演練，再依 P1–P5 排序開始。','plans','查看備份計畫',['home','plans'])
            near=[p for p in plans if sizes[p['id']]>=.8*max(1,p.get('limit_mb',500))*MB]
            if near:tip('capacity','計畫暫存額度即將用盡',f'{len(near)} 個計畫達到至少 80% 暫存上限；先接收回執釋放空間，不需把全部資料一次放進共用碟。','relay','查看待移轉封包',['home','plans','relay'],True)
        if ready:tip('ready','有封包待送出',f'目前 {len(ready)} 個封包待送；使用依優先度傳送，收到驗證回執後才釋放本機封包。','relay','前往中轉站',['home','relay'])
        if waiting:tip('waiting_ack','送出不等於已完成',f'{len(waiting)} 個封包等待新機回執。保持新機接收並驗證，勿先刪除舊機資料。','relay','查看等待回執',['home','relay','migration'])
        if not audit and plans:tip('audit_first','先建立來源完整性報告','盤點原始檔案與已回執片段，辨識尚未備份、舊版待確認及來源內容變更。','migration','開啟遷移控制中心',['home','migration'])
        if not uncovered:tip('missing_scan','找出最近遺漏來源','在遷移控制中心指定工作資料夾、修改天數，補齊智慧推薦未能涵蓋的檔案。','migration','掃描指定資料夾',['plans','migration'])
        tip('rescue','緊急搶救與恢復','依 P1–P5 及各計畫內小型、近期文件排序；低電量暫停新排程，已提交封包保留。','home','回總覽啟動或查看救援',['plans','migration'])
        if not any(p.get('kind')=='chrome_password_vault' for p in plans):
            tip('password_sender','選用：Chrome 密碼加密備份','確認公司核准後，手動匯出 CSV 至本機，再用獨立密語加密。一般明文 CSV 不應進共用碟。','password','密碼安全備份',['home','plans'])
        else:tip('password_plan','密碼加密計畫已存在','只傳送加密封包；請妥善保存密語，核對後自行刪除明文 CSV。','password','檢視密碼遷移',['plans'])
        tip('profile','計畫可移植','匯入／匯出 JSON 可重用來源與容量，不含密碼封包、密語、共用碟或進度；匯入預設手動且不自動傳送。','profile','計畫匯入／匯出',['home','plans'])
    else:
        if not t.get('restored') and not s.get('restore_mappings'):
            tip('mapping','還原前先確認新機路徑','新舊磁碟路徑不同時，可設定舊機完整資料夾路徑 → 新機還原根目錄內相對資料夾。只對未開始還原的新版封包生效。','settings','設定還原路徑對應',['home','relay','settings','migration'])
        tip('receive','在新機接收並驗證','保持兩台電腦連同一核准共享位置。'+('已啟用每 20 秒自動接收，程式需保持執行。' if s.get('auto_receive') else '尚未開啟自動接收，可手動接收。'),'relay','前往接力中轉',['home','relay'])
        if t.get('restored',0):
            tip('restore_check','重新校驗已還原檔案','檢查實際檔案是否仍存在及 SHA-256 是否相符。確認來源完整性及接收結果後再考慮處置舊機。','migration','重新校驗還原資料',['home','migration','relay'])
        tip('password_receiver','從接收的加密封包還原密碼','僅在收到已驗證加密封包後，以原密語解密到本機私有目錄。自行匯入 Chrome，完成後刪除明文 CSV。','password','密碼安全還原',['home','relay'])
        tip('bookmark_receiver','Chrome 書籤與快速存取','已還原的 Chrome 書籤可轉為 HTML 再手動匯入；Quick Access 快取跨機還原不保證。','relay','查看系統資料還原',['relay','migration'])
    tip('adaptive','自適應傳輸與到達時間','封包大小依實測速度調整，ETA 只估待送封包，不含等待接收；去重僅用已回執內容，缺失會重傳完整封包。','migration','查看傳輸與完整性',['relay','migration'])
    tip('quota','容量是中轉上限，不是總備份量','例如 300 MB 各批循環使用。伺服器回報空間可能與個人配額不同，先測試權限；部分傳送不會刪除本機完整封包。','settings','檢查網路與配額',['settings','relay'])
    return groups
