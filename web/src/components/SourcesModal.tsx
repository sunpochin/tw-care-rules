import { useEffect, useRef } from 'react';
import { ExternalLink, ShieldCheck, X } from 'lucide-react';
import { RULEPACK } from '../engine/rulepackLoader';

interface SourcesModalProps {
  open: boolean;
  onClose: () => void;
}

function getFocusableElements(container: HTMLElement): HTMLElement[] {
  const selector =
    'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';
  return Array.from(container.querySelectorAll(selector)).filter(
    (el): el is HTMLElement => el instanceof HTMLElement && !el.hasAttribute('aria-hidden'),
  );
}

export function SourcesModal({ open, onClose }: SourcesModalProps) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    if (!open) {
      return;
    }
    // 記錄觸發按鈕以利關閉後回復焦點，避免鍵盤使用者迷失位置
    if (document.activeElement instanceof HTMLElement) {
      previousFocusRef.current = document.activeElement;
    }
    (closeButtonRef.current ?? dialogRef.current)?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onCloseRef.current();
        return;
      }
      if (event.key !== 'Tab' || !dialogRef.current) {
        return;
      }
      const focusables = getFocusableElements(dialogRef.current);
      if (focusables.length === 0) {
        event.preventDefault();
        dialogRef.current.focus();
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (!first || !last) {
        return;
      }
      const active = document.activeElement;
      const insideDialog = active instanceof Node && dialogRef.current.contains(active);
      if (event.shiftKey) {
        if (!insideDialog || active === first || active === dialogRef.current) {
          event.preventDefault();
          last.focus();
        }
      } else if (!insideDialog || active === last) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      if (previousFocusRef.current?.isConnected) {
        previousFocusRef.current.focus();
      }
      previousFocusRef.current = null;
    };
  }, [open]);

  if (!open) {
    return null;
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 print:hidden"
      role="dialog"
      aria-modal="true"
      aria-labelledby="sources-modal-title"
      onClick={(event) => {
        // 點擊背景遮罩可直接關閉，提升鍵盤與觸控體驗
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="max-h-[85vh] w-full max-w-3xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl focus:outline-none"
      >
        <div className="flex items-start justify-between gap-3 border-b border-stone-200 pb-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-6 w-6 text-teal-700" aria-hidden="true" />
            <div>
              <h2 id="sources-modal-title" className="text-lg font-bold text-stone-900">
                官方來源與反幻覺驗證清冊
              </h2>
              <p className="text-xs text-stone-600">
                共驗證 {RULEPACK.verification.verified_source_count} 份官方 PDF ·{' '}
                {RULEPACK.verification.total_citations} 筆逐字引句（strict_pdf_verified:{' '}
                {String(RULEPACK.verification.strict_pdf_verified)}）
              </p>
            </div>
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-stone-500 hover:bg-stone-100 hover:text-stone-900 focus:outline-none focus:ring-2 focus:ring-teal-500 cursor-pointer"
            aria-label="關閉視窗"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <ul className="mt-4 space-y-3">
          {RULEPACK.sources.map((src) => (
            <li
              key={src.id}
              className="rounded-xl border border-stone-200 bg-stone-50 p-4 text-sm"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="font-bold text-stone-900">{src.law_title}</p>
                  <p className="text-xs text-stone-700">
                    {src.attachment_title}（{src.page_count} 頁 · 修正日期：{src.amended_date_roc}）
                  </p>
                </div>
                <a
                  href={src.page_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg border border-teal-300 bg-white px-2.5 py-1 text-xs font-medium text-teal-800 hover:bg-teal-50"
                >
                  官方頁面
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                </a>
              </div>
              <p className="mt-2 break-all font-mono text-[11px] text-stone-500">
                SHA-256: {src.sha256}
              </p>
              <p className="mt-0.5 text-[11px] text-stone-500">
                擷取時間（UTC）：{src.fetched_at_utc}
              </p>
            </li>
          ))}
        </ul>

        <p className="mt-4 text-xs leading-relaxed text-stone-600">
          驗證機制：離線 Python 管線下載全國法規資料庫原始附件後，逐筆確認每項規則的
          verbatim_quote 確實存在於所標註之 PDF 頁碼；若引句被改寫或頁碼錯誤，編譯器將拒絕產生前端規則包。
        </p>
      </div>
    </div>
  );
}
