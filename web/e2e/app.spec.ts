import { expect, test, type Page } from '@playwright/test';

/**
 * 蒐集執行期間的 console error 與未捕捉例外，確保每個流程皆維持零前端錯誤。
 */
function trackRuntimeErrors(page: Page): () => void {
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];

  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      consoleErrors.push(msg.text());
    }
  });
  page.on('pageerror', (err) => {
    pageErrors.push(err.message);
  });

  return () => {
    expect(consoleErrors, `Console errors detected: ${consoleErrors.join(' | ')}`).toEqual([]);
    expect(pageErrors, `Uncaught page errors detected: ${pageErrors.join(' | ')}`).toEqual([]);
  };
}

test('長照試算與三縣市已驗證假牙補助卡片（Issue #8）', async ({ page }) => {
  const assertNoErrors = trackRuntimeErrors(page);
  await page.goto('/');

  await expect(page.getByRole('button', { name: '122 筆原文已驗證' })).toBeVisible();

  await page.getByRole('button', { name: '第 8 級' }).click();
  await page.getByRole('button', { name: /智慧科技輔具/ }).click();
  await expect(page.getByText('NT$ 60,000')).toBeVisible();

  const localSection = page.locator('section', {
    hasText: '縣市地方加碼補助（如敬老假牙）驗證狀態',
  });
  for (const county of ['臺北市', '桃園市', '臺南市']) {
    const card = localSection.locator('article', { hasText: county });
    await expect(card).toBeVisible();
    await expect(card.getByText('官方簡章已驗證')).toBeVisible();
  }

  const taipeiCard = localSection.locator('article', { hasText: '臺北市' });
  await taipeiCard.getByRole('button', { name: /查看官方簡章原文/ }).click();
  await expect(taipeiCard.getByText(/年滿五十五歲以上列冊本市之低收入戶者/)).toBeVisible();
  await expect(taipeiCard.getByRole('link', { name: '官方來源頁面' }).first()).toBeVisible();
  await expect(taipeiCard.getByRole('link', { name: '全國法規資料庫' })).toHaveCount(0);

  const errataLink = taipeiCard.getByRole('link', { name: '回報條文修法／頁碼勘誤' }).first();
  await expect(errataLink).toBeVisible();
  await expect(errataLink).toHaveAttribute('target', '_blank');
  await expect(errataLink).toHaveAttribute('rel', 'noopener noreferrer');
  await expect(errataLink).toHaveAttribute(
    'href',
    /^https:\/\/github\.com\/sunpochin\/tw-care-rules\/issues\/new\?template=bug-report\.yml&/,
  );

  assertNoErrors();
});

test('健保專章 12 項藥物、9.72 停經條件與否定排除圖示 UX（Issues #5, #6）', async ({ page }) => {
  const assertNoErrors = trackRuntimeErrors(page);
  await page.goto('/');

  await page.getByRole('button', { name: '健保給付規定白話查（抗癌／重大傷病）' }).click();

  const drugSection = page.locator('section', { hasText: '1. 選擇要查詢的抗癌瘤藥物／專章' });
  await expect(drugSection.getByRole('button')).toHaveCount(12);
  await expect(drugSection.getByText('第 9.106 節')).toBeVisible();
  await expect(drugSection.getByText('第 9.115 節')).toBeVisible();
  await expect(drugSection.getByText('第 9.126 節')).toBeVisible();
  await expect(drugSection.getByText('第 9.129 節')).toBeVisible();

  await drugSection.getByRole('button', { name: /第 9\.72 節/ }).click();

  const answerBoolean = async (promptSnippet: string, label: '是' | '否') => {
    const group = page.locator('div.rounded-xl', { hasText: promptSnippet });
    await group.getByRole('button', { name: label, exact: true }).click();
  };

  await page.getByRole('button', { name: /停經後婦女遠端轉移乳癌（9\.72\.1）/ }).click();
  await answerBoolean('ER 或 PR ≧ 1%', '是');
  await answerBoolean('visceral crisis', '是');
  await answerBoolean('骨轉移是否「不是」唯一轉移部位', '是');
  await answerBoolean('everolimus 無效', '否');
  await answerBoolean('目前未接受卵巢功能抑制治療', '否');

  const postBranchCard = page.locator('article', { hasText: '停經後婦女遠端轉移乳癌（9.72.1）' });
  await expect(postBranchCard.getByText('目前條件不符')).toBeVisible();

  await answerBoolean('目前未接受卵巢功能抑制治療', '是');
  await expect(postBranchCard.getByText('較符合此條件')).toBeVisible();

  // Issue #6：排除條件未觸發時應顯示中性「未觸發排除」，不可出現紅色叉叉圖示
  const clearBadge = postBranchCard.getByText('未觸發排除', { exact: true });
  await expect(clearBadge).toBeVisible();
  const clearRow = clearBadge.locator('..');
  await expect(clearRow.locator('svg.text-rose-600')).toHaveCount(0);
  await expect(clearRow.locator('svg.text-stone-500')).toHaveCount(1);

  await answerBoolean('everolimus 無效', '是');
  await expect(postBranchCard.getByText('目前條件不符')).toBeVisible();
  await expect(postBranchCard.getByText('已觸發排除', { exact: true })).toBeVisible();

  assertNoErrors();
});

test('SourcesModal 開啟聚焦、Tab/Shift+Tab 焦點限制與關閉回復（Issue #7）', async ({ page }) => {
  const assertNoErrors = trackRuntimeErrors(page);
  await page.goto('/');

  const trigger = page.getByRole('button', { name: '122 筆原文已驗證' });
  await trigger.click();

  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText(/共驗證 11 份官方 PDF · 122 筆逐字引句/)).toBeVisible();

  const closeButton = dialog.getByRole('button', { name: '關閉視窗' });
  await expect(closeButton).toBeFocused();

  const lastLink = dialog.getByRole('link', { name: '官方頁面' }).last();
  await page.keyboard.press('Shift+Tab');
  await expect(lastLink).toBeFocused();

  await page.keyboard.press('Tab');
  await expect(closeButton).toBeFocused();

  // 點擊純文字標題將焦點移至 tabindex="-1" 容器後，Shift+Tab 仍須留在對話框內
  await dialog.getByRole('heading', { name: '官方來源與反幻覺驗證清冊' }).click();
  await page.keyboard.press('Shift+Tab');
  await expect(lastLink).toBeFocused();

  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();

  assertNoErrors();
});
