import type { CitationAnchor } from './types';

const GITHUB_BUG_REPORT_URL = 'https://github.com/sunpochin/tw-care-rules/issues/new';

/**
 * 僅使用公開法規引用欄位組裝靜態 GitHub Issue 勘誤回報連結。
 * 函式簽章刻意不接收任何使用者問卷答案或執行期狀態，確保零個資外洩風險。
 */
export function buildCitationFeedbackUrl(
  anchor: CitationAnchor,
  lawTitle?: string,
): string {
  const resolvedLawTitle = lawTitle?.trim() || anchor.source_id;
  const params = new URLSearchParams({
    template: 'bug-report.yml',
    title: `[勘誤] ${resolvedLawTitle} ${anchor.article_or_section}（第 ${anchor.page_number} 頁）`,
    summary: [
      `來源代碼（source_id）：${anchor.source_id}`,
      `法規名稱：${resolvedLawTitle}`,
      `條文／章節：${anchor.article_or_section}`,
      `頁碼：第 ${anchor.page_number} 頁`,
      '',
      '請說明條文修法異動、頁碼不符或引句勘誤內容：',
    ].join('\n'),
    repro: [
      `官方來源連結：${anchor.url}`,
      `引用位置：${anchor.source_id}｜${anchor.article_or_section}（第 ${anchor.page_number} 頁）`,
    ].join('\n'),
  });
  return `${GITHUB_BUG_REPORT_URL}?${params.toString()}`;
}
