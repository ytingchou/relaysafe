# RelaySafe · 備份接力

**大資料，小中轉站。** 一個面向 Windows 10/11 的本機備份與電腦遷移助手。設計目標是緊急救援、低磁碟占用，以及不用每次在共用磁碟逐一複製大量小檔案。

版本：0.6.0 Preview · 繁體中文 · 不需管理員權限（視作業系統與企業政策而定）

## 介面截圖

以下為 Windows 編譯版本實際執行時，由自動化瀏覽器擷取的畫面；內容皆為測試資料，不包含私人檔案。

### 總覽及備份計畫

| 總覽 Dashboard | 備份計畫 |
|---|---|
| ![RelaySafe 總覽](docs/screenshots/05-dashboard.png) | ![備份計畫](docs/screenshots/06-plans.png) |

![接力中轉與封包狀態](docs/screenshots/07-relay.png)

### 四步驟新手引導

第一次使用且尚未設定共用碟或計畫時，自動開啟新手引導；也可隨時從側欄重新開啟。按「稍後設定」不會套用任何草稿設定，完成確認後才會一次儲存。

| 01 選擇角色 | 02 設定中轉站 |
|---|---|
| ![選擇舊電腦或新電腦](docs/screenshots/01-welcome.png) | ![共用碟讀寫檢查](docs/screenshots/02-shared-drive.png) |
| **03 建立第一個計畫** | **04 確認設定** |
| ![建立首個備份計畫](docs/screenshots/03-first-plan.png) | ![設定確認](docs/screenshots/04-confirmation.png) |

新電腦的引導會改成選擇還原路徑，並提供每 20 秒自動接收的選項。

| 新機接收設定 | 還原完成總覽 |
|---|---|
| ![新機設定](docs/screenshots/08-receiver-setup.png) | ![還原結果](docs/screenshots/09-receiver-dashboard.png) |

### 智慧來源選取器與掃描預覽

| 樹狀選取（含 Chrome、Quick Access 專用來源） | 備份容量及重複來源預覽 |
|---|---|
| ![智慧來源選取器](docs/screenshots/10-source-picker.png) | ![容量預覽](docs/screenshots/11-source-preview.png) |

## 智慧建立備份（Smart Setup）

![智慧建立備份：三種情境與推薦計畫](docs/screenshots/12-smart-planner.png)

![已涵蓋來源提醒](docs/screenshots/13-smart-coverage.png)

從總覽、備份計畫或左側「智慧建立備份」開啟。程式僅在你開啟推薦時檢查本機常見位置和已有計畫，不讀取檔案內容、不連線外部 AI。沒有在標準位置發現的資料仍需手動加入。

| 情境 | 建議 |
|---|---|
| 緊急搶救 | 先保留桌面、文件、目前專案及 VS Code 已落盤的未存檔備份 |
| 換新電腦 | 同時檢查下載資料夾、Chrome Profile 書籤、Quick Access 等遷移項目 |
| 日常備份 | 提供建議排程（例如每日／每週），預設仍為手動，由使用者選擇 |

推薦卡片會顯示資料來源、可能涵蓋它的既有計畫、建議優先度、備份頻率及可調整的本機暫存上限。Chrome、Quick Access、VS Code 設定等選用來源預設不勾選；不推薦 SSH 私鑰位置。勾選確認後一次建立多個計畫，不覆寫舊計畫，預設不啟動備份、不自動傳送。若你明確選擇排程，程式開著時可能自動備份。

暫存預算按本機可用空間，保留至少 100 MB 或 10% 空間，扣除既有計畫尚可能使用的暫存額度估算；總上限超過建議預算時，需先降低額度。這不是壓縮後檔案大小，也不保證磁碟配額或剩餘空間不變。資料量可能大於設定額度，靠接力方式逐批送出。

總覽的智慧提醒也會依共用碟設定、未執行計畫、待移轉封包和計畫暫存使用率提供下一步按鈕。已有計畫的路徑涵蓋只是估計，排除規則可能使來源未被實際納入，不代表已完成備份。使用計畫的「預覽」核對檔案數及大小；實際搬遷仍須核對還原結果。

## 遷移控制中心（P0 + P1）

![完整性遷移報告](docs/screenshots/18-migration-control.png)

| 功能 | 行為及限制 |
|---|---|
| 端到端盤點 | 舊機針對選定計畫讀取來源，將 SHA-256 與已接收回執的片段比對：已確認、待回執、部分、未備份、來源已變更、舊版待確認。新機可另外重新校驗還原檔案現況，找出遺失與修改。 |
| 智慧遺漏偵測 | 選擇資料夾及最近修改天數，找出未被既有計畫或其排除規則實際涵蓋的檔案；勾選後建立 P1 補救計畫。 |
| 緊急救援排序 | 仍按計畫 P1～P5；在各計畫內採有限的 512 檔視窗，優先文件、小檔、近期修改檔案，不要求先掃完整顆磁碟。 |
| 電源感知 | Windows 每 20 秒回報 AC / 電池資訊時，低電量（離線且 ≤20%）暫停新排程封裝、僅允許已啟用自動傳送的封包繼續；≤5% 時安全暫停當前作業。系統或電池故障可能不回報，不能預測硬體故障。 |
| 自適應封包 | 依歷史實測網路速度調整約 8–48 MB 的封包，仍受中轉配額及計畫額度限制。壓縮檔及加密封包不重複壓縮，文字等快網路用低壓縮、慢網路提高壓縮。 |
| ETA | 顯示實測傳送速度及目前待送封包預估時間；等待新機接收、後續掃描、還原或 SMB 逾時不計入，不保證整批遷移完成時間。 |
| 跨計畫去重 | 只使用已驗證接收的片段 SHA-256 作為引用。舊機在收到正確回執前仍保留完整本機封包；新機再次讀取並驗證引用片段。引用缺失或不相容時，拒收並回退完整封包。只有預估節省達 256 KB 且本機／計畫額度允許才使用去重封包。 |
| 還原路徑對應 | 新機「設定」輸入舊機絕對資料夾路徑 => 新機還原根目錄內的相對資料夾（如 D:\Work => Projects）。新版封包帶原始來源路徑，採最長前綴匹配；僅套用尚未開始還原的版本，不覆寫既有檔案。 |

| 新機重新驗證 | 遺漏來源 |
|---|---|
| ![還原完整性](docs/screenshots/19-restore-verification.png) | ![遺漏檔案](docs/screenshots/20-missing-file.png) |

![還原路徑對應](docs/screenshots/21-path-mapping.png)

**完整性報告不是全電腦無遺漏保證。** 舊機盤點以目前所選計畫、可讀取檔案及其排除規則為準；明文密碼、不可讀取或被排除的檔案不會被宣告成功。舊版缺少片段對應記錄，標示待確認。完整報告保存在本機 `reports` 目錄，最多 100,000 檔或約 30 秒；接收端重驗約 45 秒；遺漏偵測最多 100,000 檔／約 20 秒，顯示最多 200 個最近修改候選。大型單檔、網路 I/O 及防毒掃描可延長實際時間；部分結果與警告需核對。報告與原始路徑資訊可能含敏感名稱，請遵守公司政策。

**版本一致性：** 建議兩台電腦都用新版。一般封包仍能與既有格式相容，去重引用封包需要新版接收端；不支援的接收端將拒收，舊機保有完整封包以便重傳。

## 公司網路磁碟模式（SMB / UNC）

![公司網路磁碟模式](docs/screenshots/14-network-policy.png)

Windows 預設啟用公司模式，只接受網路磁碟，支援映射磁碟（如 `Z:\Backup`）或 UNC（如 `\\server\share\migration`）。兩台機器以公司已有的 Windows 登入認證存取相同共用資料夾，不需要外接儲存裝置，不會記錄網路帳密或自動映射。建議使用 UNC，以免兩台電腦的磁碟代號不同。只在自行測試本機資料夾時關閉公司模式；已辨識的卸除式裝置一律不接受作為中轉站。部分外接 SSD 可能被 OS 判為固定磁碟，程式不是裝置管控工具，仍應遵守公司政策。

設定的 300 MB 是 RelaySafe 中轉目錄的封包總量上限，伺服器回報的可用空間可能包含其他配額；實際仍以公司配額及權限為準。斷線或寫入失敗時保留本機封包，重新連線再試；未驗證的 .uploading 封包不被接收，重傳以單批為單位。Windows 網路 I/O 可能需等待系統逾時。

## Chrome 密碼安全備份（選用）

![Chrome 密碼加密備份](docs/screenshots/15-password-vault.png)

先確認公司政策允許從 Chrome 匯出及搬移密碼。若公司停用匯出，請使用 IT 核准的方式；RelaySafe 不擷取瀏覽器密碼資料庫、不繞過 Chrome 驗證或企業限制。官方操作說明：[Chrome 密碼匯出與匯入](https://support.google.com/chrome/answer/13068232)。

1. 側欄「密碼安全備份」→ 準備本機使用者目錄。
2. 自行在 Chrome Google 密碼管理員設定中匯出 CSV，存到本機私有目錄，**不要匯出至共用碟**。
3. 明確選取 CSV，設定獨立長密語（至少 16 字元），確認公司允許遷移。
4. RelaySafe 使用 PBKDF2-HMAC-SHA256（600,000 次）與隨機 salt 衍生 AES-256-GCM 金鑰，產生經驗證加密的 `.rspw`。加密密語不儲存、不寫入設定，也不經網路中轉。建立獨立 P1 手動計畫，只搬移加密封包。
5. 加密成功後先確認封包存在，再自行刪除明文 CSV。Chrome 匯出 CSV 本身是明文，程式不代為刪除。普通備份會略過已辨識的 Chrome 密碼 CSV（常見名稱或標頭）與 Chrome Login Data；這不是全面敏感資料辨識，請勿把其他明文密碼檔納入計畫。
6. 新機接收並驗證後，側欄選取加密封包，輸入原密語，解密至使用者本機私有目錄。由 Chrome 手動匯入 CSV，核對成功後自行刪除。密語遺失無法還原；不支援 passkeys 或瀏覽器工作階段 Cookie 遷移。此功能的加密僅涵蓋密碼專用封包，其他檔案仍依原有備份機制處理。

![新機解密密碼封包](docs/screenshots/17-password-restore.png)

## 備份計畫移植

![計畫匯入與匯出](docs/screenshots/16-plan-profile.png)

側欄「計畫匯入／匯出」可匯出帶版本的 JSON，內含來源、優先順序、暫存限制、排除及頻率，不含共用碟設定、接收位置、密語、加密密碼計畫或備份進度。匯入前可勾選，重新建立唯一 ID，重名自動加尾碼；原計畫保留，預設手動且自動傳送關閉。若明確選擇保留排程可能自動開始備份，請先檢查來源路徑。JSON 路徑可能含敏感公司名稱，請在公司核准位置保存。

## 自訂來源、Chrome 書籤與 Quick Access

可在「備份計畫 → 編輯」或新手引導的來源欄位使用：

- **樹狀選取**：展開磁碟與目錄，勾選個別檔案或整個資料夾；也可直接輸入完整資料夾路徑（例如 UNC 路徑）。每個資料夾分頁最多 200 項。
- **選取多個檔案**：Windows 原生多選對話框。
- **拖曳加入**：開啟 Windows 專用拖曳視窗後，從檔案總管拖入檔案／資料夾，原始檔不會被移動。瀏覽器介面不具有讀取拖入檔案本機完整路徑的權限，所以使用獨立的原生視窗。
- **排除規則**：每行一個名稱或 glob，如 `*.tmp`、`build`、`logs/archive`、`D:/Work/cache`。無斜線時比對檔名或目錄名，含斜線時比對相對路徑，完整路徑則比對絕對路徑。排除目錄會略過其子樹；適用於預覽及實際備份。
- **容量預覽**：掃描檔案中繼資料並統計原始大小、檔案數量；除 CSV 標頭安全檢查外不讀取檔案內容，最多掃描 100,000 檔或約 12 秒（網路目錄 I/O 可能延長）。達到上限時標明部分結果，而不是完整容量。
- **重疊偵測**：提醒同計畫與其他計畫可能重疊的路徑；同計畫實際備份會去重，跨計畫只提醒、不擅自移除。

### Chrome 書籤

在「樹狀選取 / Chrome / Quick Access」勾選需要的 Chrome Profile。程式僅偵測標準位置 `%LOCALAPPDATA%\Google\Chrome\User Data\<Profile>\Bookmarks`，不加入密碼、Cookie 或歷史紀錄。需要密碼時請使用獨立的加密密碼遷移功能。若企業設定自訂 Profile 位置，可手動定位檔案（建議先以 Chrome 內建書籤匯出 HTML 作為額外備份）。Chrome 自訂使用者資料目錄需自行確認。

1. 建議關閉 Chrome 再備份。
2. 新電腦收到封包後，到「接力中轉」點擊「匯出已還原 Chrome 書籤 HTML」。
3. 每個偵測到的已還原 Chrome Profile 書籤 JSON 可產生一份 HTML，保留書籤資料夾層級。
4. 在 Chrome 書籤管理員匯入 HTML。程式不直接覆寫新電腦 Chrome Profile；已有書籤可保留。Google 官方說明：[匯入及匯出書籤](https://support.google.com/chrome/answer/96816)。

### Windows Quick Access（快速存取）

在同一選取器勾選 Quick Access 專用快取來源：

`%APPDATA%\Microsoft\Windows\Recent\AutomaticDestinations\f01b4d95cf55d32a.automaticDestinations-ms`

這是 Explorer 的原始快取備份，可能同時含近期檔案、常用資料夾與釘選路徑，請先確認公司資料移轉政策。RelaySafe 不搬移所有 Jump List 檔，也不自動替換新機 Explorer 快取。不同 Windows 版本、磁碟代號及原始資料夾路徑可能不相容，原始快取備份不等同保證釘選項目可跨機還原。需在新機按實際資料夾路徑驗證，必要時重新釘選。若要嘗試手動替換快取，應先保留新機現有快取副本，且在 Explorer 未使用該檔案時操作。

## 使用方式

### 1. 啟動（舊、新電腦都使用同一份程式）

將整個專案解壓縮到可使用的位置，例如 `D:\Apps\RelaySafe`。若公司允許且已有 Python 3.10+，雙擊 **Start-RelaySafe.cmd** 即可。原始碼啟動時需安裝 requirements.txt（密碼封包使用 cryptography）；Windows portable 版已內含依賴，不需另外安裝 Python。介面優先透過已安裝的 Edge 應用程式視窗顯示，並使用獨立的程式設定檔、停用 GPU 加速；若找不到 Edge 則使用預設瀏覽器。這不是原生 WinUI 程式。

雙擊啟動檔後若出現命令列視窗，請保留它，直到從 RelaySafe 左下角選「結束程式」。關閉介面視窗本身不會停止主程式。

指定其他資料位置：

```bat
Start-RelaySafe.cmd --data-dir "D:\MyRelaySafe"
```

預設本機資料、封包、索引、紀錄、Edge 專用 profile 位於 `D:\RelaySafe`（D 槽存在時），否則位於 `%LOCALAPPDATA%\RelaySafe`。D 槽必須有寫入權限。若有其他磁碟請明確指定 --data-dir。**D 槽與 C 槽若屬於同一實體硬碟，D 槽暫存並不是獨立備份。**

### 2. 舊電腦：先搶救

1. 第一次啟動會顯示引導；選擇「舊電腦 · 備份與傳送」。
2. 選擇企業允許且新舊兩機可讀寫的共用資料夾，例如 `Z:\Transfer\MyMigration`（使用個人專用子資料夾，不與其他人共用來源）。
3. 共用碟容量填 **300 MB**；若有其他使用者或資料，請填比剩餘配額小的值。
4. 到「備份計畫」新增計畫，點「智慧尋找」選取常見重要位置，也可手動加入任意完整路徑（每行一個目錄或檔案）。
5. 設定優先度、暫存額度、備份頻率、自動傳送。
6. 按「備份」與「優先傳送」，或在總覽按「一鍵緊急搶救」依計畫優先度逐一封裝與送出。

### 3. 新電腦：接收

1. 同樣啟動程式 → 選「新電腦 · 接收與還原」。
2. 填寫同一個共用資料夾（磁碟機代號可以不同，但必須指向相同實際資料夾）。
3. 還原資料夾建議使用新的空目錄，例如 `D:\RecoveredData`。
4. 勾選「新電腦每 20 秒自動接收」並儲存，或者手動按「接收並驗證」。
5. 回舊機再傳送，直至所有計畫備份完成；啟用自動傳送的計畫會自動輪替，排程中的未完成備份也會重試。
6. 在新電腦實際開啟抽樣重要檔案，核對所有來源與檔案數量、錯誤紀錄。不要先刪除舊機資料。

若公司政策要求掃毒、DLP 或資料移轉核准，務必先遵循政策。本程式不停用防毒、不躲避 DLP、不繞過共用磁碟配額。

## 我該如何分計畫？

以下為範例，可依本機磁碟空間調整；額度是每個計畫**尚未接收的本機封包上限**，不是限制整個還原資料量。MB 使用 1,000,000 bytes 計算。

| 範例計畫 | 優先度 | 來源 | 頻率 | 本機暫存上限 |
|---|---|---|---|---:|
| P1 救命文件 | 1 | 桌面、文件、緊急報表 | 每小時 | 500 MB |
| P2 現行工作 | 2 | D:\Work、D:\Projects | 每天 | 1,000 MB |
| P3 工程師環境 | 2 | VS Code User / Backups、必要腳本 | 每天 | 300 MB |
| P4 歷史資料 | 3 | 舊文件、完成專案 | 每週 | 1,000 MB |
| P5 大型媒體 | 5 | 相片、影片 | 手動 | 600 MB |

SSO、SSH 私鑰、API keys 與其他敏感資料僅在符合組織政策且確認必要時選取；不自動加入。Git 歷史預設保留，常用快取（如 node_modules、.venv、.next、.cache）可選擇排除。VS Code 的 Backups 位置僅是建議來源：不能保證所有未存檔分頁都已落盤。

## 接力中轉機制

```text
Old PC                 Shared drive                New PC
Source files           300 MB configured cap       Restored files
  |                             |                         ^
  v                             v                         |
D: packages (max ~48 MB) --> ready packages --> SHA-256 verification
  ^                             |                         |
  +--------- verified receipt --+----- remove package ----+
```

- 每檔分成最多 4 MB 的片段，將多個小檔／片段壓縮為約 48 MB 以內的封包，資料量大於共用碟也能輪替。共用碟小於 48 MB 時會調整封包大小。
- 來源資料只讀。用來源路徑、檔案大小、修改時間識別版本；每片段另作 SHA-256 校驗，重複執行會略過已封裝且未變更的版本。
- 檔案在搬移途中變更、拒絕存取或鎖定時會記錄錯誤，請稍後再次備份。
- 新電腦先寫入暫存檔、確認每片段且完整檔案連續性後才移到最後路徑。接收成功才寫回執。先前已收到但未完整組裝的片段仍保留在還原位置的 `.relay-incoming` 中。
- 舊電腦確認封包 SHA-256 一致的回執後，才移除自己建立的本機封包；絕不刪除原始檔案。接收端只刪除專用中轉資料夾內自己成功驗證的封包。
- 新舊檔名衝突會用版本後綴保留，絕不覆寫先前文件。
- 若中轉封包損壞，接收端保留並記錄失敗，舊電腦下次傳送會在本機原封包可驗證時重傳。
- 程式內建單例鎖、SQLite 索引、D 槽循環暫存和本機作業紀錄（約 2 MB 輪替）。

## 原創功能

- **緊急搶救**：根據 P1～P5 計畫優先度開始備份、送出。
- **智慧位置建議**：Windows 桌面、文件、下載、OneDrive、重新導向資料夾、VS Code 設定及備份、常見 D 槽專案路徑。需要使用者確認，不會無條件掃描整個電腦。
- **定額封裝**：單一計畫的本機待移轉容量限制，與共享碟容量獨立。
- **新舊電腦角色隔離**：舊機不能誤用接收按鈕產生回執；新機不能誤送備份。已有作業的資料庫不能直接切換角色或接收目的地。
- **可續跑**：封包落盤後才更新進度，已建立的檔案版本片段跨執行保留；中斷時最多重作尚未提交的封包。
- **背景排程**：手動／每小時／每天／每週；可按計畫選擇自動傳送。排程只在程式仍開啟時運作，不安裝 Windows 服務。
- **版本保留**：同名更新檔另存，新機還原目錄不覆蓋既有檔案。

## Windows binary 與版本管理

每個正式版本 tag（例如 `v0.6.0-preview`）指向含有已建置 binary 的獨立 Git commit，而不是只包含原始碼或 GitHub Releases 附件。公司環境只允許 Git clone 時也能取得完整 portable 版本：

```bat
git clone --depth 1 --branch v0.6.0-preview https://github.com/ytingchou/relaysafe.git
cd relaysafe
powershell -NoProfile -Command "Get-FileHash binary/RelaySafe-windows-x64.zip -Algorithm SHA256"
powershell -NoProfile -Command "Expand-Archive binary/RelaySafe-windows-x64.zip -DestinationPath D:\Apps\RelaySafe"
D:\Apps\RelaySafe\RelaySafe\RelaySafe.exe
```

將 checksum 與 `binary/SHA256SUMS.txt` 核對。ZIP 解壓後須保留整個目錄，無須另外安裝 Python。程式在已安裝 Edge 時使用 Edge App Mode，並預設資料目錄在 D 槽（如果存在）。

### 發布下一個版本

- 修改 `VERSION` 為下一個版本（例如 `0.2.0`），提交並 push 到 main。
- 或者至 Actions → Release Windows binary to Git tag → Run workflow，輸入版本。
- Pipeline 在 Windows runner 上執行整合測試、HTTP smoke test、PyInstaller 打包、EXE smoke test、真實 UI 新手引導與接收測試、截圖擷取，將 ZIP、SHA-256 與 build metadata commit 後才建立版本 tag。
- 同時提供 GitHub Release 附件作為額外下載途徑，但不依賴附件。
- **不要手動先建立 `v*` tag**：此工作流在所有測試與打包完成才建立 immutable tag。已存在的 tag 不會 force-push；如需修正請發布新版本。main 永遠只維護原始碼，binary 只在各自版本 tag 的 commit 內，避免一般 clone 下載所有歷史 binaries；指定版本時使用 `--depth 1 --branch`。

### 本機建置

若 Python 已可在 Windows 使用，可直接啟動源碼。若要獨立 EXE，可在允許建置的 Windows 機器安裝經核准的 PyInstaller，再執行：

```bat
Build-Windows.cmd
```

產物位於 `dist\RelaySafe\RelaySafe.exe`，需要一起複製整個 `dist\RelaySafe` 目錄（onedir，減少 onefile 自解壓磁碟及防毒開銷）。程式尚未程式碼簽署，請遵循公司軟體核准程序。

## 測試與限制

本次 Linux 環境完成：
- 三個整合測試：大型檔案、空文件、中文名稱、排除目錄、增量略過、保留版本、配額續跑、損壞封包不刪除。
- 308 MB 隨機資料經 300 MB 中轉：第一批 288,099,186 bytes，後續接收後完成剩餘搬遷，SHA-256 比對相符。
- HTTP 啟動、API 儲存計畫、啟動備份、索引及結束程式 smoke test；前端 JS 語法檢查。
- 可重跑：`python -m unittest -v` 及 `python smoke_http.py`。

**限制：** 尚未完成公司 Windows 真機、原生拖曳視窗互動、網路磁碟斷線及企業防毒相容性驗收；CI 另執行 Windows EXE 啟動測試及新手引導瀏覽器測試。不是磁碟映像工具，不會備份 ACL、NTFS ADS、Windows 系統狀態或 VSS 快照，也不能可靠擷取鎖住的資料庫；建議先匯出開啟中的資料庫。連結與 junction 預設略過。只以大小／mtime 判斷未變更版本（不會每次重讀所有檔案）；同大小且時間戳被刻意維持的修改不一定能發現。資料未加密，請只在可信且組織核准的專用共用資料夾使用。SHA-256 校驗是完整性檢查，不是身分認證或防竄改簽章。軟體不是永久備份解決方案；務必保留獨立、已驗證的備份。實際防毒速度可能不同，不保證能避免所有掃描；還原時仍須建立原始文件。

## 專案結構

- `app.py` — 本機程式、工作排程、UI API
- `engine.py` — 分片、打包、傳送、接收、驗證
- `source_tools.py` — 檔案選取、Chrome / Quick Access 偵測、排除與掃描預覽
- `smart_planner.py` — 本機智慧推薦、來源涵蓋提醒及暫存預算
- `password_vault.py` — 使用者自行匯出的 Chrome CSV 加密與本機解密
- `network_share.py` — 公司網路磁碟模式與驗證
- `plan_profiles.py` — 計畫匯入匯出
- `migration_audit.py` — 本機完整性盤點及近期遺漏來源偵測
- `migration_tools.py` — 電源感知、救援排序、自適應封包、路徑對應
- `ui.html` — 繁體中文響應式深藍/翠綠介面及新手引導
- `Start-RelaySafe.cmd` — Windows 啟動器
- `Build-Windows.cmd` — Windows 打包器
- `test_engine.py` — 備份引擎整合測試
- `smoke_http.py` — 本機 API smoke test
- `.github/workflows/windows-build.yml` — Windows 自動化測試、打包與 binary tag release pipeline
