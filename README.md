# RelaySafe · 備份接力

**大資料，小中轉站。** 一個面向 Windows 10/11 的本機備份與電腦遷移助手。設計目標是緊急救援、低磁碟占用，以及不用每次在共用磁碟逐一複製大量小檔案。

版本：0.2.0 Preview · 繁體中文 · 不需管理員權限（視作業系統與企業政策而定）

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

## 使用方式

### 1. 啟動（舊、新電腦都使用同一份程式）

將整個專案解壓縮到可使用的位置，例如 `D:\Apps\RelaySafe`。若公司允許且已有 Python 3.10+，雙擊 **Start-RelaySafe.cmd** 即可。程式只用 Python 標準函式庫；不用 pip 安裝執行期套件。介面優先透過已安裝的 Edge 應用程式視窗顯示，並使用獨立的程式設定檔、停用 GPU 加速；若找不到 Edge 則使用預設瀏覽器。這不是原生 WinUI 程式。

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

每個正式版本 tag（例如 `v0.2.0-preview`）指向含有已建置 binary 的獨立 Git commit，而不是只包含原始碼或 GitHub Releases 附件。公司環境只允許 Git clone 時也能取得完整 portable 版本：

```bat
git clone --depth 1 --branch v0.2.0-preview https://github.com/ytingchou/relaysafe.git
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

**限制：** 尚未完成公司 Windows 真機、網路磁碟斷線及企業防毒相容性驗收；CI 另執行 Windows EXE 啟動測試及新手引導瀏覽器測試。不是磁碟映像工具，不會備份 ACL、NTFS ADS、Windows 系統狀態或 VSS 快照，也不能可靠擷取鎖住的資料庫；建議先匯出開啟中的資料庫。連結與 junction 預設略過。只以大小／mtime 判斷未變更版本（不會每次重讀所有檔案）；同大小且時間戳被刻意維持的修改不一定能發現。資料未加密，請只在可信且組織核准的專用共用資料夾使用。SHA-256 校驗是完整性檢查，不是身分認證或防竄改簽章。軟體不是永久備份解決方案；務必保留獨立、已驗證的備份。實際防毒速度可能不同，不保證能避免所有掃描；還原時仍須建立原始文件。

## 專案結構

- `app.py` — 本機程式、工作排程、UI API
- `engine.py` — 分片、打包、傳送、接收、驗證
- `ui.html` — 繁體中文響應式深藍/翠綠介面及新手引導
- `Start-RelaySafe.cmd` — Windows 啟動器
- `Build-Windows.cmd` — Windows 打包器
- `test_engine.py` — 備份引擎整合測試
- `smoke_http.py` — 本機 API smoke test
- `.github/workflows/windows-build.yml` — Windows 自動化測試、打包與 binary tag release pipeline
