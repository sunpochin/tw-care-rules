# TECHNICAL.md — 架構與設計決策

## 1. 核心架構：Policy-as-Code 雙層分離

本專案將「**AI／人工解讀非結構化官方 PDF**」與「**民眾線上試算查詢**」完全解耦：

1. **離線層（`pipeline/`，Python 3.13 + `uv`）**
   - 從全國法規資料庫（`law.moj.gov.tw`）動態解析最新修正日期與 `LawGetFile.ashx` 下載連結（不寫死會隨修法失效的 `FileId`）。
   - 將原始 PDF 存放於 gitignored 的 `data/raw/` 並記錄 SHA-256 至 `manifest.json`。
   - 驗證 `rules/*.json`：
     - 結構層：Pydantic v2 `extra="forbid"` 嚴格驗證、CMS 2–8 級與交通接送第 1–4 區完整性、AST 條件節點引用之提問 ID 與運算子型別一致性（`in` 僅限 `single_select`）、`local_filename` 安全檔名限制與 `anchor.url == source.page_url` 來源綁定。
     - 反幻覺層（`--strict-pdf`）：採用 `pypdf` + `pdfplumber` **雙引擎逐頁抽取**（處理部分附件六頁面之 CMap 異常），同時驗證原始 PDF 的 SHA-256 與總頁數，經 `NFKC` 與移除排版空白後，強制檢查每筆 `CitationAnchor.verbatim_quote`（扣除空白後 ≥ 6 字元）**逐字存在於所標註的原始 PDF 頁碼**；若錯誤則拒絕編譯 `rulepack.json`。
   - 支援 `import-local-pdf`（匯入人工取得之地方簡章 PDF 並併入 `manifest.json`）與 `check-updates`（定期比對全國法規資料庫修正日期與附件下載連結，偵測修法異動後僅提醒人工重驗，絕不自動改寫規則）。
2. **線上層（`web/`，Vite + React + TypeScript + Tailwind CSS v4 + Zod）**
   - 部署為 **Cloudflare Pages** 純靜態網站，零後端、零資料庫、零執行期 LLM 呼叫。
   - 啟動時透過 Zod 再次驗證 `src/generated/rulepack.json`，避免前端使用任何 TypeScript `as` 斷言或靜默讀錯欄位。
   - 使用者的失能等級、交通分區、身分別、癌症期別與基因檢測勾選**全程僅存在瀏覽器記憶體**，不離開使用者裝置，最大化醫療隱私保護。
   - 提供 `@media print` 友善列印版「診間提問清單」，方便家屬直接列印或另存 PDF 帶往門診。

## 2. 排除的替代方案

| 替代方案 | 排除原因 |
| :--- | :--- |
| 線上即時 RAG／LLM 聊天機器人 | 癌友與長照家屬最忌諱幻覺與不確定性；即使 1% 機率編造線別或補助金額也可能造成重大誤導，且需承擔 API 成本與醫療隱私風險。 |
| 寫死 `law.moj.gov.tw` 的 `FileId` 下載連結 | 全國法規資料庫每次修法會替換 `FileId`，改由 `LawAll.aspx?pcode=...` 動態解析附件關鍵字更具韌性。 |
| 模糊比對（fuzzy match）驗證引句 | 模糊比對可能放過竄改數值（例如把 `10,020` 改成 `12,020` 或把 `CPS≧20` 改成 `CPS≧10`）。僅做 NFKC 與空白移除，保留所有標點與數字做嚴格子字串檢查。 |
| 收錄未實測抓取的地方補助數字 | 僅收錄經 `import-local-pdf` 實際匯入並通過 `verify --strict-pdf` 之公開 `.gov.tw` 官方簡章 PDF；未驗證縣市不憑記憶填寫補助金額。 |
| 執行期將整個 `rulepack.json` 信任為 `any` 或用 `as` 轉型 | 違反型別安全與專案 ESLint `consistent-type-assertions: never` 政策；改以 Zod 一次性驗證並推導靜態型別。 |

## 3. 已驗證官方資料版本（初次建立快照）

- `L0070059`《長期照顧服務申請及給付辦法》（民國 114 年 06 月 19 日修正；第二組智慧科技輔具自民國 115 年 07 月 01 日施行）
- `L0060035`《全民健康保險藥物給付項目及支付標準》附件六「藥品給付規定」（民國 115 年 08 月 24 日修正；內文標註公告民國 115 年 01 月份內容）
- `L0060015`《全民健康保險保險對象免自行負擔費用辦法》附表一（民國 113 年 09 月 16 日修正；引句一律取自第 13–27 頁「一百十四年一月一日以後適用」ICD-10-CM/PCS 2023 年版區塊）
- 地方縣市中低收入老人裝置假牙官方簡章 PDF（已匯入並逐字驗證）：
  - 臺北市（`taipei_denture_116`，民國 115 年 12 月 16 日北市社老字第 1153206777 號令公告之 116 年實施計畫）
  - 桃園市（`taoyuan_denture_115`，民國 115 年 10 月 16 日修訂）
  - 臺南市（`tainan_denture_115`，115 年度實施計畫）
- 健保署藥品給付規定後續修訂對照表 PDF（已匯入並逐字驗證）：
  - 第 `9.72` 節 CDK4/6 抑制劑（`nhi_9_72_1151201`，民國 115 年 12 月 01 日生效）
  - 第 `9.129` 節 Alpelisib（`nhi_9_129_1150601`，民國 115 年 06 月 01 日生效）

## 4. 已知限制與後續路線

- 雙引擎抽取（`pypdf` + `pdfplumber`）已擴充至 **12 個抗癌瘤藥物專章（全站共 11 份官方 PDF / 118 筆已驗證逐字引句）**；惟 `osimertinib` 專章與 `alectinib` 在目前文字層仍未完整列出，後續可搭配 PDF 頁面轉圖視覺檢核逐步補齊。
- 地方縣市加碼補助目前已完成臺北市、桃園市、臺南市三縣市假牙補助簡章驗證；其餘縣市歡迎透過 `tw-care-rules import-local-pdf` 匯入公開 `.gov.tw` 官方簡章 PDF 並逐筆通過 `verify --strict-pdf` 後納入編譯。
- `web/` 目前採 Cloudflare Pages 部署；所有計算邏輯已完全獨立於 `src/engine/`，未來可無痛包裝為 Workers Static Assets 或提供靜態 JSON API。
