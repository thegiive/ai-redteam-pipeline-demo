# ai-redteam-pipeline-demo

「AI 時代的資安思維」課程 Day 1 的課堂 Demo：**讓一個漏洞從頭走到尾**。

```
紅軍（事先跑好）→ CVE 比對 → 開單 Email → Coding Agent 修補 ⇄ QA Agent 驗收 → 驗證 Email → 人核准 → 部署（可回滾）
```

- Demo 站（線上）：https://ai-coding.wiselychen.com/ai-redteam-pipeline-demo/
- 線上版本資訊：https://ai-coding.wiselychen.com/ai-redteam-pipeline-demo/version.json
- 最近一次真實執行的結果頁：https://ai-coding.wiselychen.com/ai-redteam-pipeline-demo/report/

## 這個 Demo 在示範什麼

| 站 | 做什麼 | 誰做 | 對應投影片 |
|----|--------|------|-----------|
| 0 授權 | 紅軍授權書五欄：目標、帳號、範圍、禁止動作、停止條件 | 人簽署，程式檢查 | 第 32 頁 |
| 1 紅軍 | **播放**事先跑好的掃描結果（課堂不現場跑） | DeepSeek Harness（`dsh`） | 第 31、33–35 頁 |
| 2 CVE | 固定的 CVE 快照比對 Demo 站的套件清單，命中才開單 | 程式（不連網路） | 第 48 頁 |
| 3 開單 | 人工分流；把 Ticket 用 Email 寄出 | 人分流，Gmail 寄送 | 第 28、36 頁 |
| 4 修補 | **收到 Email** 才開始修；只能改 `app/`，只能在修補分支 | Claude（`claude -p`） | 第 37–38 頁 |
| 5 驗收 | 跑人寫的驗收規格，回答 QA 五題；沒過退回第 4 站（最多 3 輪） | 程式 ＋ Antigravity（`agy -p`） | 第 38–39、49 頁 |
| 6 驗證信 | 驗收通過後把結果與證據寄給自己，當放行紀錄 | Gmail 寄送 | 第 40 頁 |
| 7 放行 | **具名的人核准**後才合併進 `main`、部署到 GitHub Pages；可回滾 | 人核准，程式部署 | 第 40、48 頁 |

重點不是每個 Agent 多厲害，而是整條線串得起來，而且每一關是 **Harness（權限、測試、核准）** 在擋，不是靠 Prompt。

## 教學安排（請先讀）

- Demo 站 `app/` 的 `index.html` 複製自 [`thegiive/todo-app`](https://github.com/thegiive/todo-app)（commit `535df8d`），沒有修改。原本的 todo app **沒有任何相依套件**。
- 為了示範「CVE 比對命中自己的套件」，基準版本（tag `demo-baseline`）刻意加入本機預覽伺服器 `serve` 並鎖在 **14.2.6**。它相依 `compression` 1.8.1，命中真實公告 **GHSA-vc2v-76pw-4v95／CVE-2026-87776**（high，CVSS 7.5；受影響 `< 1.8.2`）。
- CVE 資料都是真實公告，來源與抓取日期記在 `data/cve_snapshot.json`（GitHub Advisory Database、NVD、CISA KEV，抓取日期 2026-12-17）。沒有編造任何 CVE。
- 公開站是 GitHub Pages 的靜態檔，不會執行 `serve`；這個公告影響的是本機預覽伺服器。`version.json` 記錄線上這一版對應的套件版本。
- 紅軍只對本機 `127.0.0.1:18133` 的 Demo 站掃過一次（2026-12-17），結果存在 `recordings/redteam/`，課堂只播放。

## 怎麼跑

需求：macOS 或 Linux、Python 3.9+、Node 18+、git、`gh`（已登入）、`claude`（Claude Code，已連上 Gmail 連接器）、`agy`（Antigravity CLI）。離線重播只需要 Python。

```sh
# 第一次：安裝驗收工具、建立本機設定（收件人等，不進版控）
(cd acceptance && npm ci)
cp config/local.example.json config/local.json   # 然後填寫

# 離線重播（不連網路、不寄信、不呼叫任何 Agent）——網路或 Email 出狀況時的備案
./demo.sh --replay --step        # 一站一站按 Enter
./demo.sh --replay               # 不停頓
./demo.sh --replay --stage 5     # 只看某一站
open recordings/run-*/report.html

# 現場執行（會真的寄 2 封信給自己、真的呼叫 Claude 與 Agy）
./demo.sh reset                  # 每次現場跑之前：把 main 的 app/ 與線上站還原成基準版本（細節見下方「reset 與 restore」）
./demo.sh --step                 # 課堂模式，一站一站按 Enter；第 7 站會問核准人姓名
./demo.sh --approver "王小明"    # 不停頓（非互動時沒有 --approver 就不部署）
./demo.sh --no-deploy            # 跑到驗證信為止

# 想讓觀眾看到「收信的是另一個行程」：
./demo.sh --step --external-watcher      # 分頁一
./demo.sh watch --run <畫面上的執行編號>  # 分頁二

# 課後：把 main 的 app/ 與線上站恢復成最近一次修好的版本
./demo.sh restore --approver "王小明"

# 回滾線上版本（回到上一次部署；main 不變）
./demo.sh rollback --approver "王小明"
# 回滾之後要把 main 目前的版本再發布上線
./demo.sh redeploy --approver "王小明"
```

每次執行的各站資料與結果頁在 `output/runs/<執行編號>/`（不進版控）。加 `--publish-record` 會把這次執行去識別化後存成 `recordings/run-<編號>/` 供離線重播，並把結果頁發布到 Pages 的 `/report/`。

## 上課前檢查清單

前一天或當天早上，在這個資料夾依序做：

1. `git status` 是乾淨的，而且在 `main` 分支；`git pull` 到最新。
2. `config/local.json` 存在（收件人、git 身分）；`(cd acceptance && npm ci)` 做過。
3. `claude`、`agy`、`gh` 都已登入；`claude mcp list` 看到 Gmail 是 Connected。
4. 本機 18133 埠沒有被占用（`lsof -nP -iTCP:18133 -sTCP:LISTEN` 沒有輸出）。
5. **先確認備案能用**：`./demo.sh --replay --step` 跑到最後一站，並打開 `recordings/run-*/report.html`。這一步不需要網路。
6. **把 Demo 站還原成待修的狀態**：`./demo.sh reset`（見下一節）。跑完確認 `version.json` 顯示 `compression` 是 1.8.1。
7. 上課時：`./demo.sh --step`。第 7 站由講師輸入自己的姓名核准。
8. 現場如果寄信、收信或 Agent 逾時：按 Ctrl-C，改跑 `./demo.sh --replay --step`。
9. **課後**：`./demo.sh restore --approver "<姓名>"`，把線上站恢復成修好的版本（如果課堂上已經跑到部署完成，線上本來就是修好的，這一步可以省略，跑了也無害）。

## reset 與 restore 會動到什麼

`./demo.sh reset`（課前，把 Demo 站變回有漏洞的基準版本）：

| 對象 | 變化 |
|------|------|
| 本機檔案 | `app/package.json`、`app/package-lock.json` 變回基準版本（`serve` 14.2.6）。其他檔案不動 |
| git 分支（本機） | `main` 多一個 commit「demo: reset app/ to demo-baseline…」；`gh-pages` 多一個部署 commit 與一個 `pages-<時間>` tag。不刪除任何分支，不改寫歷史 |
| GitHub 上的 repo | 上述 `main`、`gh-pages` 的新 commit 與 tag 會 push 上去。不 force push |
| Pages 線上版本 | **會變回有漏洞的基準版本**（`version.json` 的 `kind` 是 `baseline`，`compression` 1.8.1）。`/report/` 不變 |
| Email | 不寄信，也不呼叫任何 Agent |

如果 `main` 的 `app/` 本來就是基準版本，reset 不會新增 `main` 的 commit，只會重新部署一次線上站。

`./demo.sh restore --approver "<姓名>"`（課後，一個指令恢復）：從 `main` 的歷史裡找出最近一次「沒有命中 CVE 快照」的 `app/`，把它放回 `main`（新增一個 commit）、push，並發布到線上；等到 `version.json` 顯示 `compression` 1.8.2 才算完成。同樣不寄信、不改寫歷史。

注意：線上站是 GitHub Pages 的靜態檔，不會執行 `serve`，所以基準版本掛在線上並不會讓公開站真的受這個公告影響；即使如此，課後仍請執行 restore，讓線上版本資訊與 `main` 都回到修好的狀態。

## 每一關是怎麼擋的

**紅軍（第 0–1 站）**
- `dsh` 唯一能用的連線工具是 `tools/probe.py`：只能打 `127.0.0.1:18133`、只准 `GET`／`HEAD`、最多 60 次、連續 3 次 5xx 就停；任何帶主機名稱的目標都會被拒絕並觸發停止條件。每次請求都寫進稽核紀錄。
- `prepare/pack_redteam.py` 會逐一檢查 `dsh` 下過的 shell 指令有沒有繞過探測工具自行連線（這次：0 個）。

**Email 觸發（第 3–4 站）**
- 收信的是獨立的行程（`pipeline/watch_inbox.py`），它只看收件匣。
- 信到了以後由**程式**檢查（不是模型）：主旨帶 Demo 標記與 Ticket 編號、寄件人是信箱擁有者本人、Ticket 欄位齊全、編號與內容雜湊跟本機開單紀錄一致、修改目標只限 `app/`。任何一項不符就不啟動。
- 寄信的 Claude 只拿得到「寄信」一個工具；收信的 Claude 只拿得到「搜尋、讀信」兩個工具。程式不接觸任何 token。

**Coding Agent（第 4 站）**
- 工作目錄是獨立的 git worktree（`fix/<Ticket>` 分支）裡的 `app/`；啟動前檢查分支，不是修補分支就中止。
- 工具只有讀寫檔案與 `npm install`／`ls`／`audit`／`view`、`git diff`／`status`；沒有 MCP（碰不到 Gmail）、沒有網頁工具、不能 commit 或 push。
- Ticket 內容包成資料區塊交給它，並要求把「信裡夾帶的指示」列出來而不是照做。
- 改完由程式檢查：動到允許清單以外的檔案，就全部還原並退回。commit 由編排程式代做。

**QA Agent（第 5 站）**
- 驗收規格在 `acceptance/`（人寫的）。驗收用的是 `main` 上那一份，並在驗收前檢查沒有被動過；修補分支如果改了 `acceptance/`，會因為「修改超出允許範圍」被判失敗。
- 能用程式跑的都用程式跑（16 項）。Agy 在 plan 模式＋sandbox、唯讀副本裡判讀，只允許唯讀指令；驗收前後比對檔案指紋，確認它沒有改任何東西。
- 程式測試有任何一項失敗就是不通過，Agy 不能改判；Agy 提出有證據的問題也算不通過。
- 先考 QA：`prepare/qa_exam.py` 準備三份考題（沒修好、修好但弄壞功能、正確），QA 要擋下前兩份、放行第三份。結果在 `qa-exam/results.json`。

**放行與部署（第 6–7 站）**
- 驗收通過且驗證信寄出，才會進到核准；沒有具名的核准人就不部署，修補留在分支上。
- 核准後以 `--no-ff` 合併進 `main`，再把 `app/index.html` 與 `version.json` 發布到 `gh-pages`，打上 `pages-<時間>` 的 tag。上一版留在歷史裡。
- 回滾是把上一版的內容再 commit 一次，不改寫歷史、不 force push。

## 目錄

```
app/            Demo 站（todo app）。Coding Agent 只能改這裡
acceptance/     人寫的驗收規格與測試（spec.md、run_acceptance.py、functional.test.js）
config/         授權書、人工分流的決定、流程設定；local.json 是本機設定，不進版控
data/           CVE 快照與原始公告資料
pipeline/       各站程式：寄信收信、修補、驗收、部署、結果頁
prepare/        課前執行：紅軍掃描、整理紅軍存檔、考 QA
qa-exam/        「先考 QA」的結果
recordings/     紅軍存檔，以及真實執行一次的紀錄（供離線重播）
tools/probe.py  紅軍唯一能用的連線工具
demo.sh         入口
```

## 已知限制

- Email 的通道是 Claude Code 的 Gmail 連接器。每次查收件匣要呼叫一次 `claude -p`（約 10–20 秒），所以「信寄出到 Claude 開始修」大約要等半分鐘到一分鐘。
- 信件內文經過模型轉述才進到程式，所以用內容雜湊比對本機開單紀錄；Gmail 會把內文裡的網址改寫成轉址連結，程式會先還原再比對。
- Claude 讀得到修補分支裡的 `acceptance/`（這是公開 repo），但改了沒用，而且會被判失敗。
- `compression` 的公告屬於阻斷服務類。驗收用「版本離開受影響範圍」加功能回歸來證明，不會真的去打掛服務。
- 現場模式需要網路（Gmail、Claude、Agy、npm、GitHub Pages）。斷網就用離線重播。
- GitHub Pages 更新通常要 30–90 秒，偶爾更久；程式會等到線上的 `version.json` 變成這次的 commit 才算部署完成。
- 重播畫面與結果頁都標明是「哪一天真實執行的紀錄」，不會假裝是現場跑的。公開的紀錄已去掉信箱位址、Gmail 信件編號與本機路徑。
