import { describe, expect, it } from 'vitest';
import { buildCitationFeedbackUrl } from '../citationFeedback';
import type { CitationAnchor } from '../types';

describe('buildCitationFeedbackUrl', () => {
  const sampleAnchor: CitationAnchor = {
    source_id: 'nhi_oncology_9_72',
    article_or_section: '第 9.72 節 9.72.1',
    page_number: 3,
    verbatim_quote: '僅作為測試資料之公開條文引句，不應出現於查詢參數或夾帶使用者資訊',
    url: 'https://www.nhi.gov.tw/ch/cp-12345-abc.html',
  };

  it('產生指向 bug-report.yml 模板的靜態 GitHub Issue 連結並預填公開引用欄位', () => {
    const rawUrl = buildCitationFeedbackUrl(sampleAnchor, '全民健康保險藥物給付項目及支付標準');
    const parsed = new URL(rawUrl);

    expect(parsed.origin + parsed.pathname).toBe(
      'https://github.com/sunpochin/tw-care-rules/issues/new',
    );
    expect(parsed.searchParams.get('template')).toBe('bug-report.yml');

    const title = parsed.searchParams.get('title') ?? '';
    const summary = parsed.searchParams.get('summary') ?? '';
    const repro = parsed.searchParams.get('repro') ?? '';

    expect(title).toContain('全民健康保險藥物給付項目及支付標準');
    expect(title).toContain(sampleAnchor.article_or_section);
    expect(title).toContain('第 3 頁');

    expect(summary).toContain(sampleAnchor.source_id);
    expect(summary).toContain('全民健康保險藥物給付項目及支付標準');
    expect(summary).toContain(sampleAnchor.article_or_section);
    expect(summary).toContain('第 3 頁');

    expect(repro).toContain(sampleAnchor.url);
    expect(repro).toContain(sampleAnchor.source_id);
    expect(repro).toContain(sampleAnchor.article_or_section);
    expect(repro).toContain('第 3 頁');
  });

  it('未傳入 lawTitle 時安全退回 source_id', () => {
    const rawUrl = buildCitationFeedbackUrl(sampleAnchor);
    const parsed = new URL(rawUrl);
    const title = parsed.searchParams.get('title') ?? '';
    const summary = parsed.searchParams.get('summary') ?? '';

    expect(title).toContain(sampleAnchor.source_id);
    expect(summary).toContain(sampleAnchor.source_id);
  });

  it('嚴格只包含公開模板參數，不含任何使用者問卷答案或 PII 欄位', () => {
    const rawUrl = buildCitationFeedbackUrl(sampleAnchor, '長期照顧服務申請及給付辦法');
    const parsed = new URL(rawUrl);

    // 僅允許 GitHub Issue Form 所需的四個公開欄位，避免挾帶任何問卷或執行期狀態
    expect(Array.from(parsed.searchParams.keys())).toEqual([
      'template',
      'title',
      'summary',
      'repro',
    ]);

    const serializedParams = parsed.searchParams.toString();
    expect(rawUrl.startsWith('https://github.com/sunpochin/tw-care-rules/issues/new?template=bug-report.yml&')).toBe(true);
    expect(parsed.searchParams.get('summary') ?? '').not.toContain(sampleAnchor.verbatim_quote);
    expect(serializedParams).not.toMatch(/cms|income|tier|answer|patient|diagnosis|pii/i);
  });
});
