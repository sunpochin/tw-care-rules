import { useMemo, useState } from 'react';
import {
  Check,
  CheckCircle2,
  ClipboardCopy,
  HelpCircle,
  MinusCircle,
  Printer,
  XCircle,
} from 'lucide-react';
import { RULEPACK } from '../engine/rulepackLoader';
import {
  buildDoctorChecklistText,
  evaluateDrugRule,
  type AnswerMap,
  type ConditionEvaluation,
  type TriState,
} from '../engine/nhiEvaluator';
import { CitationDrawer } from './CitationDrawer';

function statusBadge(status: TriState): { text: string; className: string } {
  switch (status) {
    case 'matched':
      return {
        text: '較符合此條件',
        className: 'bg-emerald-100 text-emerald-900 border-emerald-300',
      };
    case 'unmatched':
      return {
        text: '目前條件不符',
        className: 'bg-rose-100 text-rose-900 border-rose-300',
      };
    case 'pending':
      return {
        text: '尚有條件待確認',
        className: 'bg-amber-100 text-amber-900 border-amber-300',
      };
  }
}

function ConditionTree({
  node,
  depth = 0,
  negated = false,
}: {
  node: ConditionEvaluation;
  depth?: number;
  negated?: boolean;
}) {
  // 否定節點（not）下，子條件「未成立」代表未觸發排除（安全），改用中性圖示與文字避免誤看成不符
  const isNegatedClear = negated && node.status === 'unmatched';
  const isNegatedTriggered = negated && node.status === 'matched';

  const Icon = isNegatedClear
    ? MinusCircle
    : isNegatedTriggered
      ? XCircle
      : node.status === 'matched'
        ? CheckCircle2
        : node.status === 'unmatched'
          ? XCircle
          : HelpCircle;
  const iconColor = isNegatedClear
    ? 'text-stone-500'
    : isNegatedTriggered
      ? 'text-rose-600'
      : node.status === 'matched'
        ? 'text-emerald-600'
        : node.status === 'unmatched'
          ? 'text-rose-600'
          : 'text-amber-600';

  const srPrefix = negated
    ? node.status === 'unmatched'
      ? '排除條件未觸發：'
      : node.status === 'matched'
        ? '已觸發排除條件：'
        : '待確認排除條件：'
    : node.status === 'matched'
      ? '已符合：'
      : node.status === 'unmatched'
        ? '未符合：'
        : '待確認：';

  const negatedBadge = negated
    ? node.status === 'unmatched'
      ? { text: '未觸發排除', className: 'bg-stone-100 text-stone-700' }
      : node.status === 'matched'
        ? { text: '已觸發排除', className: 'bg-rose-100 text-rose-900' }
        : { text: '待確認', className: 'bg-amber-100 text-amber-900' }
    : null;

  return (
    <div className={depth > 0 ? 'ml-5 mt-1.5' : 'mt-2'}>
      <div className="flex flex-wrap items-start gap-2 text-sm">
        <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${iconColor}`} aria-hidden="true" />
        <span className={isNegatedClear ? 'text-stone-600' : 'text-stone-800'}>
          <span className="sr-only">{srPrefix}</span>
          {node.labelZh}
        </span>
        {negatedBadge && (
          <span
            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${negatedBadge.className}`}
          >
            {negatedBadge.text}
          </span>
        )}
      </div>
      {node.children.length > 0 && (
        <div className="border-l border-stone-200 pl-1">
          {node.children.map((child, idx) => (
            <ConditionTree
              key={`${child.labelZh}-${idx}`}
              node={child}
              depth={depth + 1}
              negated={node.op === 'not'}
            />
          ))}
        </div>
      )}
    </div>
  );
}

export function NhiExplorerTab() {
  const drugs = RULEPACK.nhi_oncology.drugs;
  const [selectedDrugId, setSelectedDrugId] = useState<string>(drugs[0]?.id ?? '');
  const [answersByDrug, setAnswersByDrug] = useState<Record<string, AnswerMap>>({});
  const [copied, setCopied] = useState(false);

  const selectedDrug = drugs.find((d) => d.id === selectedDrugId) ?? drugs[0];
  const currentAnswers: AnswerMap = useMemo(
    () => (selectedDrug ? (answersByDrug[selectedDrug.id] ?? {}) : {}),
    [selectedDrug, answersByDrug],
  );

  const evaluations = useMemo(() => {
    if (!selectedDrug) {
      return [];
    }
    return evaluateDrugRule(selectedDrug, currentAnswers);
  }, [selectedDrug, currentAnswers]);

  const checklistText = useMemo(() => {
    if (!selectedDrug) {
      return '';
    }
    return buildDoctorChecklistText(selectedDrug, evaluations);
  }, [selectedDrug, evaluations]);

  if (!selectedDrug) {
    return null;
  }

  const updateAnswer = (questionId: string, value: string | boolean) => {
    setCopied(false);
    setAnswersByDrug((prev) => ({
      ...prev,
      [selectedDrug.id]: {
        ...(prev[selectedDrug.id] ?? {}),
        [questionId]: value,
      },
    }));
  };

  const resetCurrent = () => {
    setCopied(false);
    setAnswersByDrug((prev) => ({
      ...prev,
      [selectedDrug.id]: {},
    }));
  };

  const handleCopyChecklist = async () => {
    try {
      await navigator.clipboard.writeText(checklistText);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm space-y-3 print:hidden">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg font-bold text-stone-900">1. 選擇要查詢的抗癌瘤藥物／專章</h2>
          <span className="text-xs text-stone-500">{RULEPACK.nhi_oncology.effective_label_zh}</span>
        </div>

        <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {drugs.map((drug) => {
            const active = drug.id === selectedDrug.id;
            return (
              <button
                key={drug.id}
                type="button"
                onClick={() => {
                  setSelectedDrugId(drug.id);
                  setCopied(false);
                }}
                className={`rounded-xl border p-3.5 text-left transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                  active
                    ? 'border-teal-700 bg-teal-50 ring-1 ring-teal-700'
                    : 'border-stone-200 bg-white hover:border-teal-400'
                }`}
                aria-pressed={active}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded bg-stone-100 px-2 py-0.5 text-xs font-mono font-semibold text-stone-700">
                    第 {drug.section_code} 節
                  </span>
                </div>
                <p className="mt-1.5 text-sm font-bold text-stone-900">{drug.drug_display_zh}</p>
                <p className="mt-1 text-xs text-stone-600">
                  {drug.cancer_types_zh.join(' · ')}
                </p>
              </button>
            );
          })}
        </div>
      </section>

      <section className="rounded-2xl border border-stone-200 bg-white p-5 sm:p-6 shadow-sm space-y-5">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-bold text-stone-900">
              {selectedDrug.drug_display_zh}
            </h2>
            <button
              type="button"
              onClick={resetCurrent}
              className="text-xs font-medium text-stone-600 underline hover:text-stone-900 cursor-pointer print:hidden"
            >
              清除目前勾選
            </button>
          </div>
          <p className="text-sm leading-relaxed text-stone-700">{selectedDrug.summary_plain_zh}</p>
          <p className="text-xs text-teal-800">{selectedDrug.latest_effective_note_zh}</p>
          <CitationDrawer key={selectedDrug.id} citations={selectedDrug.citations} label="查看條文總覽引句" />
        </div>

        <div className="border-t border-stone-200 pt-4 space-y-4 print:hidden">
          <h3 className="text-base font-bold text-stone-900">
            2. 勾選已知病理或治療狀況（不確定可先留空）
          </h3>
          {selectedDrug.questions.map((q) => {
            const val = currentAnswers[q.id];
            return (
              <div key={q.id} className="space-y-2 rounded-xl bg-stone-50 p-4">
                <p className="text-sm font-semibold text-stone-900">{q.prompt_zh}</p>
                {q.help_zh && <p className="text-xs text-stone-600">{q.help_zh}</p>}

                {q.input_type === 'boolean' ? (
                  <div className="flex flex-wrap gap-2" role="group" aria-label={q.prompt_zh}>
                    {[
                      { value: true, label: '是' },
                      { value: false, label: '否' },
                    ].map((opt) => {
                      const active = val === opt.value;
                      return (
                        <button
                          key={String(opt.value)}
                          type="button"
                          onClick={() => updateAnswer(q.id, opt.value)}
                          className={`min-h-[40px] min-w-[76px] rounded-lg border px-4 py-1.5 text-sm font-semibold cursor-pointer focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                            active
                              ? 'border-teal-700 bg-teal-700 text-white'
                              : 'border-stone-300 bg-white text-stone-800 hover:border-teal-400'
                          }`}
                          aria-pressed={active}
                        >
                          {opt.label}
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap" role="group" aria-label={q.prompt_zh}>
                    {q.options.map((opt) => {
                      const active = val === opt.value;
                      return (
                        <button
                          key={opt.value}
                          type="button"
                          onClick={() => updateAnswer(q.id, opt.value)}
                          className={`min-h-[40px] rounded-lg border px-3.5 py-2 text-left text-sm font-medium cursor-pointer focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                            active
                              ? 'border-teal-700 bg-teal-700 text-white'
                              : 'border-stone-300 bg-white text-stone-800 hover:border-teal-400'
                          }`}
                          aria-pressed={active}
                        >
                          {opt.label_zh}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* 列印／另存 PDF 專用精簡診間提問清單，方便門診攜帶 */}
      <section className="hidden print:block rounded-xl border border-stone-400 p-4">
        <h3 className="text-base font-bold text-stone-900">診間提問清單（列印版）</h3>
        <pre className="mt-2 whitespace-pre-wrap font-sans text-xs leading-relaxed text-stone-900">
          {checklistText}
        </pre>
      </section>

      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-lg font-bold text-stone-900">3. 給付情境條件拆解</h3>
          <div className="flex flex-wrap items-center gap-2 print:hidden">
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-2 rounded-xl border border-teal-700 bg-white px-4 py-2.5 text-sm font-semibold text-teal-800 shadow-sm hover:bg-teal-50 focus:outline-none focus:ring-2 focus:ring-teal-500 cursor-pointer"
            >
              <Printer className="h-4 w-4" aria-hidden="true" />
              列印／存成 PDF
            </button>
            <button
              type="button"
              onClick={() => {
                void handleCopyChecklist();
              }}
              className="inline-flex items-center gap-2 rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-teal-800 focus:outline-none focus:ring-2 focus:ring-teal-500 cursor-pointer"
            >
              {copied ? (
                <>
                  <Check className="h-4 w-4" aria-hidden="true" />
                  已複製診間提問清單
                </>
              ) : (
                <>
                  <ClipboardCopy className="h-4 w-4" aria-hidden="true" />
                  一鍵複製診間提問清單
                </>
              )}
            </button>
          </div>
        </div>

        <div className="space-y-4">
          {evaluations.map((ev) => {
            const badge = statusBadge(ev.status);
            return (
              <article
                key={`${selectedDrug.id}:${ev.branch.id}`}
                className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="text-base font-bold text-stone-900">{ev.branch.title_zh}</h4>
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badge.className}`}
                    >
                      {badge.text}
                    </span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        ev.branch.prior_auth_required
                          ? 'bg-orange-100 text-orange-900'
                          : 'bg-stone-100 text-stone-700'
                      }`}
                    >
                      {ev.branch.prior_auth_required ? '須事前審查' : '依條文規定辦理'}
                    </span>
                  </div>
                </div>

                <p className="mt-2 text-sm leading-relaxed text-stone-700">
                  {ev.branch.plain_explanation_zh}
                </p>
                <p className="mt-1.5 text-xs text-stone-600">
                  <strong>審查備註：</strong>
                  {ev.branch.prior_auth_note_zh}
                </p>

                <ConditionTree node={ev.detail} />

                {ev.branch.key_limits_zh.length > 0 && (
                  <div className="mt-3 rounded-lg bg-stone-50 p-3 text-xs text-stone-700">
                    <p className="font-semibold text-stone-900">關鍵限制：</p>
                    <ul className="mt-1 list-disc pl-4 space-y-0.5">
                      {ev.branch.key_limits_zh.map((lim) => (
                        <li key={lim}>{lim}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="mt-3 rounded-lg border border-teal-100 bg-teal-50/40 p-3 text-xs text-teal-950">
                  <p className="font-semibold">建議在診間詢問醫師：</p>
                  <ul className="mt-1 list-disc pl-4 space-y-0.5">
                    {ev.branch.doctor_questions_zh.map((dq) => (
                      <li key={dq}>{dq}</li>
                    ))}
                  </ul>
                </div>

                <CitationDrawer citations={ev.branch.citations} />
              </article>
            );
          })}
        </div>
      </section>

      <section className="rounded-2xl border border-stone-200 bg-white p-5 sm:p-6 shadow-sm space-y-4">
        <div>
          <h3 className="text-lg font-bold text-stone-900">
            常見重大傷病項目與證明有效期限（速查）
          </h3>
          <p className="mt-1 text-xs text-stone-500">{RULEPACK.major_illness.effective_label_zh}</p>
        </div>

        <div className="grid gap-3 md:grid-cols-2">
          {RULEPACK.major_illness.categories.map((cat) => (
            <article
              key={cat.category_code}
              className="rounded-xl border border-stone-200 bg-stone-50/60 p-4"
            >
              <h4 className="text-sm font-bold text-stone-900">{cat.title_zh}</h4>
              <p className="mt-1 text-xs font-semibold text-teal-800">有效期限：{cat.validity_zh}</p>
              <p className="mt-1.5 text-xs leading-relaxed text-stone-700">
                {cat.summary_plain_zh}
              </p>
              <CitationDrawer citations={cat.citations} label="查看附表一原文" />
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
