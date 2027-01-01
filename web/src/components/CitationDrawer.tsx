import { useState } from 'react';
import { ChevronDown, ChevronUp, ExternalLink, ShieldCheck } from 'lucide-react';
import type { CitationAnchor } from '../engine/types';
import { SOURCE_BY_ID } from '../engine/rulepackLoader';
import { buildCitationFeedbackUrl } from '../engine/citationFeedback';

interface CitationDrawerProps {
  citations: CitationAnchor[];
  label?: string;
}

export function CitationDrawer({ citations, label = '查看官方原文引句與頁碼' }: CitationDrawerProps) {
  const [open, setOpen] = useState(false);

  if (citations.length === 0) {
    return null;
  }

  return (
    <div className="mt-3 border-t border-stone-200 pt-2">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex items-center gap-1.5 text-sm font-medium text-teal-800 hover:text-teal-950 focus:outline-none focus:ring-2 focus:ring-teal-500 rounded px-1 py-0.5 cursor-pointer"
        aria-expanded={open}
      >
        <ShieldCheck className="h-4 w-4 shrink-0 text-teal-700" aria-hidden="true" />
        <span>
          {label}（{citations.length} 筆已核對）
        </span>
        {open ? (
          <ChevronUp className="h-4 w-4 shrink-0" aria-hidden="true" />
        ) : (
          <ChevronDown className="h-4 w-4 shrink-0" aria-hidden="true" />
        )}
      </button>

      {open && (
        <ul className="mt-2 space-y-2">
          {citations.map((anchor, idx) => {
            const src = SOURCE_BY_ID.get(anchor.source_id);
            return (
              <li
                key={`${anchor.source_id}-${anchor.page_number}-${idx}`}
                className="rounded-lg border border-teal-100 bg-teal-50/50 p-3 text-sm text-stone-700"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-medium text-teal-900">
                  <span>
                    {src ? `${src.law_title}｜${src.attachment_title}` : anchor.source_id}
                    {' · '}
                    {anchor.article_or_section}（第 {anchor.page_number} 頁）
                  </span>
                  <a
                    href={anchor.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-teal-800 underline hover:text-teal-950"
                  >
                    {anchor.url.includes('law.moj.gov.tw') ? '全國法規資料庫' : '官方來源頁面'}
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                </div>
                <blockquote className="mt-1.5 border-l-2 border-teal-500 pl-2.5 text-stone-800 leading-relaxed">
                  「{anchor.verbatim_quote}」
                </blockquote>
                <div className="mt-2 flex justify-end">
                  {/* 僅以公開引用欄位預填勘誤 Issue，不存取或傳遞任何使用者問卷答案 */}
                  <a
                    href={buildCitationFeedbackUrl(anchor, src?.law_title)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-xs text-stone-600 underline hover:text-teal-900 focus:outline-none focus:ring-2 focus:ring-teal-500 rounded"
                  >
                    回報條文修法／頁碼勘誤
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
