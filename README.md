# tw-care-rules

台灣長照與健保給付規定 **Policy-as-Code** 工具：離線用 Python 驗證全國法規資料庫官方 PDF 逐字引句並編譯規則包，線上透過 **Cloudflare Pages** 純靜態網站提供零幻覺、零個資外傳的確定性試算與診間提問清單。

> **定位與可見度提醒**：本專案目前為 **Private**，待 owner 複核所有條文核對、免責聲明與邊界測試後，再評估轉為公開開源。網站僅協助閱讀官方規定與準備提問清單，不構成醫療診斷、用藥建議或補助核定保證。

## 核心模組

- **Module A｜長照四包錢與輔具試算**（《長期照顧服務申請及給付辦法》`L0070059`）
  - CMS 第 2–8 級：照顧及專業服務（月）、交通接送第 1–4 區切換試算（月，依附表二與附表五精準計算各區額度與部分負擔）、輔具及居家無障礙（3 年 4 萬元第一組／115 年 7 月起 3 年 6 萬元智慧科技輔具第二組擇一）、喘息服務（年）
  - 低收／中低收／一般戶部分負擔比率（附表五），金額採無條件捨去
  - 1966 事前評估核定防踩雷提醒與逐字法規引句抽屜
  - 地方加碼補助（如敬老假牙）：已內建 `import-local-pdf` 官方簡章匯入器；因自動化探測尚遇 404 或空回應，`rules/local_subsidies.json` 誠實保留空清單，避免混入未驗證數字
- **Module B｜健保給付規定白話查（抗癌／重大傷病）**（`L0060035` 附件六、`L0060015` 附表一）
  - 涵蓋第 9 節抗癌瘤藥物 **8 個代表條目**：`9.18 Trastuzumab`、`9.29 Erlotinib`、`9.69 免疫檢查點抑制劑`、`9.70 Pertuzumab`、`9.72 CDK4/6 抑制劑`、`9.74 Cabozantinib`、`9.76 Midostaurin`、`9.85 PARP 抑制劑`（共 **77 筆**官方 PDF 逐字引句已通過嚴格驗證）
  - 三值邏輯互動條件樹（`matched` / `unmatched` / `pending`）＋一鍵複製／**列印或存成 PDF** 診間提問清單
  - 民國 114 年以後適用之常見重大傷病項目與證明有效期限速查

## 目錄結構

```text
tw-care-rules/
├── pipeline/          # Python 3.13 (uv) 離線抓檔、PDF 逐字驗證、規則包編譯器
├── rules/             # 經人工整理並通過 PDF 逐字驗證的結構化規則 JSON
├── web/               # Vite + React + TypeScript + Tailwind v4 純靜態前端（Cloudflare Pages）
│   ├── public/        # _headers（安全標頭）與 _redirects（SPA 導向）
│   └── src/generated/ # 由 pipeline 編譯輸出之 rulepack.json
└── data/raw/          # （gitignored）官方下載 PDF 與 SHA-256 manifest.json
```

## Quickstart

### 1. 離線管線（抓官方 PDF → 嚴格逐字驗證 → 編譯規則包）

```bash
cd pipeline
uv sync --python 3.13
uv run tw-care-rules fetch
uv run tw-care-rules verify --strict-pdf
uv run tw-care-rules build-rulepack
uv run tw-care-rules check-updates
uv run pytest -v
```

匯入人工取得的縣市官方補助簡章 PDF（會自動計算 SHA-256 與頁數並併入 `data/raw/manifest.json`）：

```bash
uv run tw-care-rules import-local-pdf \
  --file /path/to/official.pdf \
  --source-id county_subsidy_115 \
  --pcode LOCAL_XXX \
  --law-title "XX市補助辦法" \
  --attachment-title "115年簡章.pdf" \
  --amended-date "民國 115 年 01 月 01 日" \
  --page-url "https://example.gov.tw/subsidy"
```

### 2. 前端純靜態網站

```bash
cd web
npm ci
npm run lint && npm run typecheck && npm run test && npm run build
npm run dev
```

## 部署到 Cloudflare Pages

1. 登入 Cloudflare Dashboard → **Workers & Pages** → **Create** → **Pages** → **Connect to Git**，選擇 `sunpochin/tw-care-rules`。
2. 建置設定填入：
   - **Production branch**：`main`
   - **Root directory**：`web`
   - **Framework preset**：`Vite`
   - **Build command**：`npm run build`
   - **Build output directory**：`dist`
3. 無需任何環境變數或後端 API 金鑰；`web/public/_headers` 與 `_redirects` 會自動套用安全標頭與 SPA 導向。

> 註：若未來需要邊緣動態 API（例如自動排程比對法規修法異動或地方簡章提交），可另行評估遷移至 Cloudflare Workers Static Assets；目前純靜態查詢站採 Cloudflare Pages 最簡潔零維運。
