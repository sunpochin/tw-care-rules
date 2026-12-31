import { useMemo, useState } from 'react';
import { AlertTriangle, Calculator, ExternalLink, Info, ShieldCheck } from 'lucide-react';
import { RULEPACK } from '../engine/rulepackLoader';
import {
  calculateLtcBenefits,
  formatNtd,
  INCOME_TIER_LABELS,
} from '../engine/ltcCalculator';
import type { IncomeTier } from '../engine/types';
import { CitationDrawer } from './CitationDrawer';

const INCOME_TIERS: IncomeTier[] = ['low', 'mid_low', 'general'];
const CMS_LEVELS: number[] = [2, 3, 4, 5, 6, 7, 8];

export function LtcCalculatorTab() {
  const [cmsLevel, setCmsLevel] = useState<number>(4);
  const [incomeTier, setIncomeTier] = useState<IncomeTier>('general');
  const defaultOptionId = RULEPACK.ltc.assistive_options[0]?.id ?? 'group1_standard';
  const [assistiveOptionId, setAssistiveOptionId] = useState<string>(defaultOptionId);
  const [transportationZone, setTransportationZone] = useState<number>(1);

  const result = useMemo(
    () =>
      calculateLtcBenefits(
        RULEPACK.ltc,
        cmsLevel,
        incomeTier,
        assistiveOptionId,
        transportationZone,
      ),
    [cmsLevel, incomeTier, assistiveOptionId, transportationZone],
  );

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-amber-950 shadow-sm">
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" aria-hidden="true" />
          <div className="space-y-1 text-sm leading-relaxed">
            <p className="font-semibold">重要防踩雷提醒：先評估核定、再購買或施工</p>
            <p>{RULEPACK.ltc.prior_approval_warning_zh}</p>
          </div>
        </div>
      </section>

      <section className="rounded-2xl border border-stone-200 bg-white p-5 sm:p-6 shadow-sm space-y-5">
        <div className="flex items-center gap-2">
          <Calculator className="h-5 w-5 text-teal-700" aria-hidden="true" />
          <h2 className="text-lg font-bold text-stone-900">試算條件（純瀏覽器計算，不上傳任何資料）</h2>
        </div>

        <div className="space-y-2">
          <label className="block text-sm font-semibold text-stone-800">
            1. 長照需要等級（CMS 第 2–8 級）
          </label>
          <p className="text-xs text-stone-500">
            第 1 級為未失能，依附表二備註不納入給付範圍。
          </p>
          <div className="flex flex-wrap gap-2" role="group" aria-label="選擇 CMS 等級">
            {CMS_LEVELS.map((level) => {
              const active = level === cmsLevel;
              return (
                <button
                  key={level}
                  type="button"
                  onClick={() => setCmsLevel(level)}
                  className={`min-h-[44px] min-w-[68px] rounded-xl border px-3 py-2 text-sm font-semibold transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                    active
                      ? 'border-teal-700 bg-teal-700 text-white shadow-sm'
                      : 'border-stone-300 bg-white text-stone-800 hover:border-teal-400 hover:bg-teal-50'
                  }`}
                  aria-pressed={active}
                >
                  第 {level} 級
                </button>
              );
            })}
          </div>
        </div>

        <div className="space-y-2">
          <label className="block text-sm font-semibold text-stone-800">
            2. 福利身分別（影響法定部分負擔比率）
          </label>
          <div className="grid gap-2 sm:grid-cols-3" role="group" aria-label="選擇身分別">
            {INCOME_TIERS.map((tier) => {
              const active = tier === incomeTier;
              return (
                <button
                  key={tier}
                  type="button"
                  onClick={() => setIncomeTier(tier)}
                  className={`min-h-[48px] rounded-xl border px-4 py-2.5 text-left text-sm font-semibold transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                    active
                      ? 'border-teal-700 bg-teal-700 text-white shadow-sm'
                      : 'border-stone-300 bg-white text-stone-800 hover:border-teal-400 hover:bg-teal-50'
                  }`}
                  aria-pressed={active}
                >
                  {INCOME_TIER_LABELS[tier]}
                </button>
              );
            })}
          </div>
        </div>

        <div className="space-y-2">
          <label className="block text-sm font-semibold text-stone-800">
            3. 輔具及居家無障礙方案（擇一申請）
          </label>
          <div className="grid gap-3 sm:grid-cols-2" role="group" aria-label="選擇輔具方案">
            {RULEPACK.ltc.assistive_options.map((opt) => {
              const active = opt.id === assistiveOptionId;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setAssistiveOptionId(opt.id)}
                  className={`rounded-xl border p-4 text-left transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                    active
                      ? 'border-teal-700 bg-teal-50 ring-1 ring-teal-700'
                      : 'border-stone-300 bg-white hover:border-teal-400'
                  }`}
                  aria-pressed={active}
                >
                  <p className="text-sm font-bold text-stone-900">{opt.label_zh}</p>
                  <p className="mt-1 text-xs leading-relaxed text-stone-600">{opt.summary_zh}</p>
                  {opt.effective_note_zh && (
                    <p className="mt-1.5 text-xs font-medium text-teal-800">
                      {opt.effective_note_zh}
                    </p>
                  )}
                </button>
              );
            })}
          </div>
        </div>

        <div className="space-y-2">
          <p className="text-sm font-semibold text-stone-800">
            4. 交通接送區域分區（D 碼，依附表三認定）
          </p>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4" role="group" aria-label="選擇交通接送分區">
            {RULEPACK.ltc.transportation_zones.map((z) => {
              const active = z.zone === transportationZone;
              return (
                <button
                  key={z.zone}
                  type="button"
                  onClick={() => setTransportationZone(z.zone)}
                  className={`min-h-[44px] rounded-xl border px-3 py-2 text-left text-xs font-semibold transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                    active
                      ? 'border-teal-700 bg-teal-700 text-white shadow-sm'
                      : 'border-stone-300 bg-white text-stone-800 hover:border-teal-400 hover:bg-teal-50'
                  }`}
                  aria-pressed={active}
                >
                  <div>{z.label_zh}</div>
                  <div className={`mt-0.5 font-normal ${active ? 'text-teal-100' : 'text-stone-500'}`}>
                    自付 {z.low_pct}%／{z.mid_low_pct}%／{z.general_pct}%
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </section>

      <section className="space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="text-lg font-bold text-stone-900">
            試算結果：CMS 第 {result.cmsLevel} 級 · {result.incomeTierLabelZh}
          </h3>
          <span className="text-xs text-stone-500">{RULEPACK.ltc.effective_label_zh}</span>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          {result.packages.map((pkg) => (
            <article
              key={pkg.serviceCode}
              className="flex flex-col justify-between rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <h4 className="text-base font-bold text-stone-900">{pkg.labelZh}</h4>
                  <span className="shrink-0 rounded-full bg-teal-100 px-2.5 py-0.5 text-xs font-semibold text-teal-900">
                    {pkg.periodLabelZh}
                  </span>
                </div>

                <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl bg-stone-50 p-3 text-center">
                  <div>
                    <p className="text-xs text-stone-500">給付額度上限</p>
                    <p className="mt-1 text-sm font-bold text-stone-900 sm:text-base">
                      {formatNtd(pkg.quotaNtd)}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-stone-500">
                      用滿自付（{pkg.copayPct}%）
                    </p>
                    <p className="mt-1 text-sm font-bold text-amber-800 sm:text-base">
                      {formatNtd(pkg.copayAtFullQuotaNtd)}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-stone-500">政府最高補助</p>
                    <p className="mt-1 text-sm font-bold text-teal-800 sm:text-base">
                      {formatNtd(pkg.govSubsidyAtFullQuotaNtd)}
                    </p>
                  </div>
                </div>

                {pkg.noteZh && (
                  <p className="mt-3 text-xs leading-relaxed text-stone-600">{pkg.noteZh}</p>
                )}
              </div>

              <CitationDrawer citations={pkg.citations} />
            </article>
          ))}
        </div>
      </section>

      <section className="rounded-2xl border border-stone-200 bg-white p-5 sm:p-6 shadow-sm space-y-4">
        <div className="flex items-start gap-2.5">
          <Info className="mt-0.5 h-5 w-5 shrink-0 text-stone-500" aria-hidden="true" />
          <div className="space-y-1.5 text-sm text-stone-700 leading-relaxed">
            <h3 className="font-bold text-stone-900">縣市地方加碼補助（如敬老假牙）驗證狀態</h3>
            <p>{RULEPACK.local_subsidies.status_note_zh}</p>
            <ul className="list-disc pl-5 text-xs text-stone-600 space-y-1 pt-1">
              {RULEPACK.ltc.notes_zh.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </div>
        </div>

        {RULEPACK.local_subsidies.programs.length > 0 && (
          <div className="grid gap-4 pt-2 md:grid-cols-2 lg:grid-cols-3">
            {RULEPACK.local_subsidies.programs.map((prog) => (
              <article
                key={prog.id}
                className="flex flex-col justify-between rounded-xl border border-stone-200 bg-stone-50/70 p-4"
              >
                <div className="space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="rounded-full bg-teal-700 px-2.5 py-0.5 text-xs font-bold text-white">
                      {prog.county_zh}
                    </span>
                    {prog.verification_status === 'verified_official' && (
                      <span className="inline-flex items-center gap-1 rounded-full border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-900">
                        <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                        官方簡章已驗證
                      </span>
                    )}
                  </div>

                  <h4 className="text-sm font-bold text-stone-900 leading-snug">
                    {prog.program_name_zh}
                  </h4>
                  <p className="text-xs leading-relaxed text-stone-700">{prog.summary_zh}</p>

                  <div className="rounded-lg border border-teal-200 bg-teal-50/60 p-2.5 text-xs text-teal-950 leading-relaxed">
                    <p className="font-semibold">補助重點</p>
                    <p className="mt-0.5">{prog.benefit_summary_zh}</p>
                  </div>

                  <ul className="list-disc pl-4 space-y-1 text-xs text-stone-700">
                    {prog.eligibility_points_zh.map((pt) => (
                      <li key={pt}>{pt}</li>
                    ))}
                  </ul>
                </div>

                <div className="mt-3 space-y-1">
                  <a
                    href={prog.official_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-semibold text-teal-800 underline hover:text-teal-950"
                  >
                    前往{prog.county_zh}官方公告頁面
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                  <CitationDrawer citations={prog.citations} label="查看官方簡章原文" />
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
