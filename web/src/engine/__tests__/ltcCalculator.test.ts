import { describe, expect, it } from 'vitest';
import { RULEPACK } from '../rulepackLoader';
import { calculateLtcBenefits, computeCopayNtd } from '../ltcCalculator';

describe('ltcCalculator', () => {
  it('無條件捨去部分負擔小數點', () => {
    // 10,020 * 16% = 1,603.2 -> 無條件捨去為 1,603
    expect(computeCopayNtd(10020, 16)).toBe(1603);
    // 15,460 * 5% = 773
    expect(computeCopayNtd(15460, 5)).toBe(773);
    expect(computeCopayNtd(40000, 0)).toBe(0);
    expect(computeCopayNtd(0, 30)).toBe(0);
  });

  it('正確計算 CMS 第 2 級低收入戶四包錢額度與 0% 自付', () => {
    const res = calculateLtcBenefits(RULEPACK.ltc, 2, 'low', 'group1_standard');
    expect(res.cmsLevel).toBe(2);
    const care = res.packages.find((p) => p.serviceCode === 'care_professional');
    const assistive = res.packages.find((p) => p.serviceCode === 'assistive_home');
    const respite = res.packages.find((p) => p.serviceCode === 'respite');

    expect(care?.quotaNtd).toBe(10020);
    expect(care?.copayAtFullQuotaNtd).toBe(0);
    expect(care?.govSubsidyAtFullQuotaNtd).toBe(10020);
    expect(assistive?.quotaNtd).toBe(40000);
    expect(assistive?.copayAtFullQuotaNtd).toBe(0);
    expect(respite?.quotaNtd).toBe(32340);
  });

  it('正確計算 CMS 第 8 級一般戶與第二組智慧科技輔具 6 萬元', () => {
    const res = calculateLtcBenefits(RULEPACK.ltc, 8, 'general', 'group2_smart_tech');
    const care = res.packages.find((p) => p.serviceCode === 'care_professional');
    const transport = res.packages.find((p) => p.serviceCode === 'transportation');
    const assistive = res.packages.find((p) => p.serviceCode === 'assistive_home');
    const respite = res.packages.find((p) => p.serviceCode === 'respite');

    expect(care?.quotaNtd).toBe(36180);
    expect(care?.copayPct).toBe(16);
    expect(care?.copayAtFullQuotaNtd).toBe(Math.floor((36180 * 16) / 100));
    expect(transport?.quotaNtd).toBe(1680);
    expect(transport?.copayPct).toBe(30);
    expect(transport?.govSubsidyAtFullQuotaNtd).toBe(1176);
    expect(assistive?.quotaNtd).toBe(60000);
    expect(assistive?.copayPct).toBe(30);
    expect(assistive?.copayAtFullQuotaNtd).toBe(18000);
    expect(respite?.quotaNtd).toBe(48510);
  });

  it('正確計算交通接送第四區額度與最高政府補助', () => {
    const general = calculateLtcBenefits(RULEPACK.ltc, 4, 'general', 'group1_standard', 4);
    const transportG = general.packages.find((p) => p.serviceCode === 'transportation');
    expect(transportG?.quotaNtd).toBe(2400);
    expect(transportG?.copayPct).toBe(21);
    expect(transportG?.copayAtFullQuotaNtd).toBe(504);
    expect(transportG?.govSubsidyAtFullQuotaNtd).toBe(1896);

    const midLow = calculateLtcBenefits(RULEPACK.ltc, 4, 'mid_low', 'group1_standard', 4);
    const transportM = midLow.packages.find((p) => p.serviceCode === 'transportation');
    expect(transportM?.copayAtFullQuotaNtd).toBe(168);
    expect(transportM?.govSubsidyAtFullQuotaNtd).toBe(2232);
  });

  it('未知輔具方案或交通分區時立即拋錯', () => {
    expect(() => calculateLtcBenefits(RULEPACK.ltc, 4, 'general', 'unknown_opt')).toThrow();
    expect(() => calculateLtcBenefits(RULEPACK.ltc, 4, 'general', 'group1_standard', 5)).toThrow();
  });

  it('CMS 等級超出 2–8 級時立即拋錯', () => {
    expect(() => calculateLtcBenefits(RULEPACK.ltc, 1, 'general', 'group1_standard')).toThrow();
    expect(() => calculateLtcBenefits(RULEPACK.ltc, 9, 'general', 'group1_standard')).toThrow();
  });

  it('地方加碼補助收錄 3 縣市已驗證官方簡章且含引句與公告連結', () => {
    expect(RULEPACK.local_subsidies.programs).toHaveLength(3);
    for (const prog of RULEPACK.local_subsidies.programs) {
      expect(prog.verification_status).toBe('verified_official');
      expect(prog.citations.length).toBeGreaterThan(0);
      expect(prog.official_url).toMatch(/\.gov\.(taipei|tw)/);
    }
  });
});
