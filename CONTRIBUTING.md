<!-- 檔案用途：人類貢獻者指南與快速上手；所在層：根目錄；主要關聯：AGENTS.md、TECHNICAL.md、pipeline/tests/、web/。 -->
# 參與貢獻 tw-care-rules

感謝你一起讓台灣的長照與健保給付規定更好讀、更透明、更可靠！本專案採 **Policy-as-Code 雙層分離**架構：離線 Python 管線以官方 PDF 逐字驗證每條規則，線上 Cloudflare Pages 前端完全純靜態、零後端、零執行期 LLM 呼叫。

提出修改前，請先閱讀 [AGENTS.md](AGENTS.md) 了解專案規範與反幻覺原則。

## 快速開始（Quick Start）

1. Fork 並 clone 本專案，接著準備離線管線與前端環境：
   ```sh
   # 離線 Python 管線（Python 3.13 + uv）
   cd pipeline
   uv sync --python 3.13
   uv run pytest -v
   uv run tw-care-rules fetch
   # 注意：fetch 會以內建來源覆寫 manifest.json；驗證前請先依下方「非內建官方來源還原指令」補回 5 份 PDF
   uv run tw-care-rules verify --strict-pdf
   uv run tw-care-rules build-rulepack

   # 純靜態前端（Node.js 22+）
   cd ../web
   npm ci
   npm run lint && npm run typecheck && npm run test && npm run build
   ```
2. 閱讀 [TECHNICAL.md](TECHNICAL.md) 與你要修改的模組範圍。
3. 歡迎從 [`good first issue`](https://github.com/sunpochin/tw-care-rules/labels/good%20first%20issue) 或 [`help wanted`](https://github.com/sunpochin/tw-care-rules/labels/help%20wanted) 標籤挑選任務。

## 歡迎貢獻的方向

- **擴充健保抗癌藥專章**：補齊 `rules/nhi_section9_oncology.json`（例如肺腺癌、大腸癌、血癌等高關注條目），須附官方 PDF 頁碼與逐字引句。
- **補齊縣市地方加碼補助**：使用 `uv run tw-care-rules import-local-pdf` 匯入官方公開簡章 PDF（不要 commit 原始 PDF 或 `data/raw/`），整理至 `rules/local_subsidies.json`（填入真實 `official_url` 與對應的 `CitationAnchor.source_id`／`url`）並通過 `verify --strict-pdf`。**注意：`uv run tw-care-rules fetch` 會以內建來源覆寫 `data/raw/manifest.json`，清除已匯入的地方來源紀錄**；因此每次在全新環境或執行 `fetch` 後，都必須先依 PR 說明記錄的官方下載頁與參數，逐筆重新執行以下指令還原 `manifest.json`，再執行 `verify --strict-pdf` 與 `build-rulepack`（請在 PR 說明中附上完整還原參數，且 `--page-url` 須與 `CitationAnchor.url` 完全一致）：
  ```sh
  # 從 repo 根目錄於子 shell 執行；執行 fetch 後若 data/raw/ 仍留有既有 PDF，或要更新既有本地來源，都必須加上 --overwrite
  (cd pipeline && uv run tw-care-rules import-local-pdf \
    --file <PDF 絕對路徑> \
    --source-id <source_id> \
    --pcode <pcode> \
    --law-title "<法規或簡章名稱>" \
    --attachment-title "<附件名稱>" \
    --amended-date "<公告或修正日期>" \
    --page-url "<官方公開頁面 URL>")
  ```

### 非內建官方來源還原指令（5 份 PDF）

執行 `uv run tw-care-rules fetch` 後、執行 `verify --strict-pdf` 前，請先下載並逐筆還原以下 5 份非內建官方 PDF：

```sh
# 1. 臺北市 116 年假牙補助（官方公告頁：https://dosw.gov.taipei/cp.aspx?n=504ccd746b074dae&s=33103352076FE4A1）
(cd pipeline && uv run tw-care-rules import-local-pdf \
  --file <taipei_denture_116.pdf 絕對路徑> \
  --source-id taipei_denture_116 \
  --pcode LOCAL_TPE_DENTURE \
  --law-title "臺北市政府社會局辦理中低收入老人補助裝置假牙及維修實施計畫" \
  --attachment-title "臺北市政府社會局辦理中低收入老人補助裝置假牙及維修實施計畫-116年.pdf" \
  --amended-date "民國 115 年 12 月 16 日" \
  --page-url "https://dosw.gov.taipei/cp.aspx?n=504ccd746b074dae&s=33103352076FE4A1" \
  --overwrite)

# 2. 桃園市 115 年修訂假牙補助（官方公告頁：https://sab.tycg.gov.tw/News_Content.aspx?n=7374&sms=11907&s=684803）
(cd pipeline && uv run tw-care-rules import-local-pdf \
  --file <taoyuan_denture_115.pdf 絕對路徑> \
  --source-id taoyuan_denture_115 \
  --pcode LOCAL_TYN_DENTURE \
  --law-title "桃園市辦理中低收入老人裝置假牙補助實施計畫" \
  --attachment-title "1-桃園市辦理中低收入老人裝置假牙補助實施計畫-115修正.pdf" \
  --amended-date "民國 115 年 10 月 16 日" \
  --page-url "https://sab.tycg.gov.tw/News_Content.aspx?n=7374&sms=11907&s=684803" \
  --overwrite)

# 3. 臺南市 115 年度假牙補助（官方公告頁：https://sab.tainan.gov.tw/News_Content.aspx?n=21370&s=4378300）
(cd pipeline && uv run tw-care-rules import-local-pdf \
  --file <tainan_denture_115.pdf 絕對路徑> \
  --source-id tainan_denture_115 \
  --pcode LOCAL_TNN_DENTURE \
  --law-title "臺南市 115 年度中低收入老人補助裝置假牙實施計畫" \
  --attachment-title "臺南市115年度中低收入老人補助裝置假牙實施計畫.pdf" \
  --amended-date "民國 115 年度" \
  --page-url "https://sab.tainan.gov.tw/News_Content.aspx?n=21370&s=4378300" \
  --overwrite)

# 4. 健保署第 9.72 節 CDK4/6 抑制劑修訂對照表（115/12/1 生效）
(cd pipeline && uv run tw-care-rules import-local-pdf \
  --file <nhi_9_72_1151201.pdf 絕對路徑> \
  --source-id nhi_9_72_1151201 \
  --pcode NHI_9_72_1151201 \
  --law-title "全民健康保險藥品給付規定第 9.72 節修訂對照表" \
  --attachment-title "藥品給付規定修訂對照表-第9.72節CDK4/6抑制劑(115年12月1日生效).pdf" \
  --amended-date "民國 115 年 12 月 01 日" \
  --page-url "https://www.nhi.gov.tw/ch/dl-104108-0d9c7d9a66224a27951e2b50a377e2f8-1.pdf" \
  --overwrite)

# 5. 健保署第 9.129 節 Alpelisib 修訂對照表（115/6/1 生效）
(cd pipeline && uv run tw-care-rules import-local-pdf \
  --file <nhi_9_129_1150601.pdf 絕對路徑> \
  --source-id nhi_9_129_1150601 \
  --pcode NHI_9_129_1150601 \
  --law-title "全民健康保險藥品給付規定第 9.129 節修訂對照表" \
  --attachment-title "藥品給付規定修訂對照表-第9.129節Alpelisib(115年6月1日生效).pdf" \
  --amended-date "民國 115 年 06 月 01 日" \
  --page-url "https://www.nhi.gov.tw/ch/dl-98965-4a58782b1fdd4aec84dd94f00dce8458-1.pdf" \
  --overwrite)
```
- **法規異動與引句勘誤**：回報條文修正日期變動、錯別字、計算邏輯或無障礙／排版改善建議。
- **邊界測試與文件**：補充 `pipeline/tests/`、`web/src/engine/__tests__/` 單元測試或白話說明。

## 核心架構原則

- **零幻覺規則（Zero Fabricated Rules）**：嚴禁憑記憶撰寫額度、自付比率、用藥線別、生物標記門檻或縣市補助。每筆規則都必須附帶 `CitationAnchor` 並在本地通過 `verify --strict-pdf`。
- **純瀏覽器確定性執行**：`web/` 不得加入任何執行期 LLM 呼叫、追蹤碼或將使用者作答上傳至伺服器的行為。
- **零 TypeScript `as` 斷言**：ESLint 已啟用 `@typescript-eslint/consistent-type-assertions: ["error", { "assertionStyle": "never" }]`（允許 `as const`）。
- **嚴禁提交原始 PDF 或個資**：絕對不要 commit `data/raw/`、`.env*`、金鑰或任何真實病歷／個人醫療資訊（PII）。
- **清楚的定位說明**：所有文案須維持「協助閱讀官方規定與準備診間／申請提問清單」，不構成醫療診斷、用藥建議或補助核定保證。

## Pull Request 檢查清單

- [ ] 從 `main` 開立獨立功能分支（建議先開 Issue 或認領既有 Issue）。
- [ ] 修改 `rules/*.json` 時已重新執行 `uv run tw-care-rules verify --strict-pdf` 與 `uv run tw-care-rules build-rulepack`，並一併提交更新後的 `web/src/generated/rulepack.json`。
- [ ] 已從 repo 根目錄執行 `(cd pipeline && uv run pytest -v)` 與 `(cd web && npm run lint && npm run typecheck && npm run test && npm run build)`。
- [ ] PR 說明清楚交代「為什麼修改」、驗證結果與是否有使用 AI 輔助開發。
- [ ] 未提交 `data/raw/`、秘密金鑰或真實醫療個資。
