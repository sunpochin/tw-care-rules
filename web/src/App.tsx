import { useState } from 'react';
import { FileText, HeartHandshake, ShieldAlert, ShieldCheck } from 'lucide-react';
import { RULEPACK } from './engine/rulepackLoader';
import { LtcCalculatorTab } from './components/LtcCalculatorTab';
import { NhiExplorerTab } from './components/NhiExplorerTab';
import { SourcesModal } from './components/SourcesModal';

type ActiveTab = 'ltc' | 'nhi';

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('ltc');
  const [sourcesOpen, setSourcesOpen] = useState(false);

  return (
    <div className="min-h-screen bg-stone-50 text-stone-900 flex flex-col">
      <div className="bg-teal-950 text-teal-50 text-xs sm:text-sm print:bg-white print:text-stone-900 print:border-b print:border-stone-400">
        <div className="mx-auto flex max-w-5xl items-start gap-2 px-4 py-2.5">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300 print:text-stone-700" aria-hidden="true" />
          <p className="leading-relaxed">{RULEPACK.disclaimer_zh}</p>
        </div>
      </div>

      <header className="border-b border-stone-200 bg-white">
        <div className="mx-auto max-w-5xl px-4 py-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-xs font-semibold tracking-wider text-teal-700 uppercase">
                tw-care-rules · 台灣官方條文白話工具
              </p>
              <h1 className="mt-1 text-2xl sm:text-3xl font-extrabold tracking-tight text-stone-900">
                長照額度試算 ＆ 健保給付規定查詢
              </h1>
              <p className="mt-1.5 text-sm text-stone-600">
                純瀏覽器確定性計算（零 LLM 幻覺、零個資外傳），每條規則皆附全國法規資料庫逐字引句與頁碼。
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSourcesOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-teal-200 bg-teal-50 px-3.5 py-2 text-xs font-semibold text-teal-900 hover:bg-teal-100 cursor-pointer print:hidden"
            >
              <ShieldCheck className="h-4 w-4 text-teal-700" aria-hidden="true" />
              {RULEPACK.verification.total_citations} 筆原文已驗證
            </button>
          </div>

          <nav className="mt-5 flex flex-wrap gap-2 print:hidden" aria-label="主要功能切換">
            <button
              type="button"
              onClick={() => setActiveTab('ltc')}
              className={`inline-flex min-h-[46px] items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-bold transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                activeTab === 'ltc'
                  ? 'bg-teal-700 text-white shadow-sm'
                  : 'bg-stone-100 text-stone-700 hover:bg-stone-200'
              }`}
              aria-current={activeTab === 'ltc' ? 'page' : undefined}
            >
              <HeartHandshake className="h-4 w-4" aria-hidden="true" />
              長照四包錢與輔具試算
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('nhi')}
              className={`inline-flex min-h-[46px] items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-bold transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                activeTab === 'nhi'
                  ? 'bg-teal-700 text-white shadow-sm'
                  : 'bg-stone-100 text-stone-700 hover:bg-stone-200'
              }`}
              aria-current={activeTab === 'nhi' ? 'page' : undefined}
            >
              <FileText className="h-4 w-4" aria-hidden="true" />
              健保給付規定白話查（抗癌／重大傷病）
            </button>
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-6 sm:py-8">
        {activeTab === 'ltc' ? <LtcCalculatorTab /> : <NhiExplorerTab />}
      </main>

      <footer className="border-t border-stone-200 bg-white py-6 text-xs text-stone-600">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4">
          <p>
            資料來源：全國法規資料庫（L0070059 / L0060035 / L0060015）與已驗證縣市官方簡章 · 規則編譯時間（UTC）：
            {RULEPACK.generated_at_utc}
          </p>
          <button
            type="button"
            onClick={() => setSourcesOpen(true)}
            className="font-semibold text-teal-800 underline hover:text-teal-950 cursor-pointer print:hidden"
          >
            開啟官方來源與 SHA-256 驗證清冊
          </button>
        </div>
      </footer>

      <SourcesModal open={sourcesOpen} onClose={() => setSourcesOpen(false)} />
    </div>
  );
}

export default App;
