import type {
  CitationAnchor,
  IncomeTier,
  LtcCentralRuleSet,
  LtcCopayEntry,
  LtcTransportationZone,
  ServiceCode,
} from './types';

export interface LtcPackageCalculation {
  serviceCode: ServiceCode;
  labelZh: string;
  periodLabelZh: string;
  quotaNtd: number;
  quotaRangeMaxNtd?: number;
  copayPct: number;
  // 若以額度全數用滿估算，部分負擔與政府給付金額（依法無條件捨去部分負擔）
  copayAtFullQuotaNtd: number;
  govSubsidyAtFullQuotaNtd: number;
  noteZh: string | null | undefined;
  citations: CitationAnchor[];
}

export interface LtcCalculationResult {
  cmsLevel: number;
  incomeTier: IncomeTier;
  incomeTierLabelZh: string;
  assistiveOptionId: string;
  assistiveOptionLabelZh: string;
  assistiveEffectiveNoteZh: string | null | undefined;
  transportationZone: number;
  transportationZoneLabelZh: string;
  packages: LtcPackageCalculation[];
}

export const INCOME_TIER_LABELS: Record<IncomeTier, string> = {
  low: '第一類：長照低收入戶',
  mid_low: '第二類：長照中低收入戶',
  general: '第三類：長照一般戶',
};

function getCopayPct(
  entry: Pick<LtcCopayEntry, 'low_pct' | 'mid_low_pct' | 'general_pct'>,
  incomeTier: IncomeTier,
): number {
  switch (incomeTier) {
    case 'low':
      return entry.low_pct;
    case 'mid_low':
      return entry.mid_low_pct;
    case 'general':
      return entry.general_pct;
  }
}

/**
 * 依法規附表五備註：部分負擔費用以小數點後無條件捨去計算。
 */
export function computeCopayNtd(amountNtd: number, copayPct: number): number {
  if (amountNtd <= 0 || copayPct <= 0) {
    return 0;
  }
  return Math.floor((amountNtd * copayPct) / 100);
}

/**
 * 純確定性計算長照四包錢各項目於指定 CMS 等級、身分別、輔具方案與交通分區的法定額度與部分負擔。
 */
export function calculateLtcBenefits(
  ltc: LtcCentralRuleSet,
  cmsLevel: number,
  incomeTier: IncomeTier,
  assistiveOptionId: string,
  transportationZone = 1,
): LtcCalculationResult {
  const tier = ltc.tiers.find((t) => t.cms_level === cmsLevel);
  if (!tier) {
    throw new Error(`不支援的 CMS 長照等級：${cmsLevel}（僅支援 2 至 8 級）`);
  }

  const assistiveOption = ltc.assistive_options.find((opt) => opt.id === assistiveOptionId);
  if (!assistiveOption) {
    throw new Error(`不支援的輔具方案 ID：${assistiveOptionId}`);
  }

  const zoneEntry: LtcTransportationZone | undefined = ltc.transportation_zones.find(
    (z) => z.zone === transportationZone,
  );
  if (!zoneEntry) {
    throw new Error(`不支援的交通接送分區：${transportationZone}（僅支援第 1 至 4 區）`);
  }

  const copayMap = new Map<ServiceCode, LtcCopayEntry>(
    ltc.copay_rates.map((entry) => [entry.service_code, entry]),
  );

  const buildPkg = (
    serviceCode: ServiceCode,
    quotaNtd: number,
    extraCitations: CitationAnchor[],
    options?: {
      overrideRate?: Pick<LtcCopayEntry, 'low_pct' | 'mid_low_pct' | 'general_pct'>;
      overrideNoteZh?: string | null;
    },
  ): LtcPackageCalculation => {
    const entry = copayMap.get(serviceCode);
    if (!entry) {
      throw new Error(`規則包缺少服務項目部分負擔比率：${serviceCode}`);
    }
    const copayPct = getCopayPct(options?.overrideRate ?? entry, incomeTier);
    const copayAtFullQuotaNtd = computeCopayNtd(quotaNtd, copayPct);
    return {
      serviceCode,
      labelZh: entry.label_zh,
      periodLabelZh: entry.period_label_zh,
      quotaNtd,
      copayPct,
      copayAtFullQuotaNtd,
      govSubsidyAtFullQuotaNtd: quotaNtd - copayAtFullQuotaNtd,
      noteZh: options?.overrideNoteZh ?? entry.note_zh,
      citations: [...extraCitations, ...entry.citations],
    };
  };

  return {
    cmsLevel,
    incomeTier,
    incomeTierLabelZh: INCOME_TIER_LABELS[incomeTier],
    assistiveOptionId: assistiveOption.id,
    assistiveOptionLabelZh: assistiveOption.label_zh,
    assistiveEffectiveNoteZh: assistiveOption.effective_note_zh,
    transportationZone: zoneEntry.zone,
    transportationZoneLabelZh: zoneEntry.label_zh,
    packages: [
      buildPkg('care_professional', tier.care_professional_monthly_ntd, tier.citations),
      buildPkg('transportation', zoneEntry.monthly_quota_ntd, zoneEntry.citations, {
        overrideRate: zoneEntry,
        // 依附表二、附表五精準套用所選分區額度與部分負擔比率，避免誤將第一區當成全區最高補助
        overrideNoteZh: `目前試算第 ${zoneEntry.zone} 區（每月上限 ${zoneEntry.monthly_quota_ntd.toLocaleString('zh-TW')} 元；部分負擔比率 低收 ${zoneEntry.low_pct}%／中低收 ${zoneEntry.mid_low_pct}%／一般戶 ${zoneEntry.general_pct}%，實際分區依附表三認定）。`,
      }),
      buildPkg('assistive_home', assistiveOption.quota_ntd, assistiveOption.citations, {
        overrideNoteZh: `${assistiveOption.summary_zh}${assistiveOption.effective_note_zh ? `（${assistiveOption.effective_note_zh}）` : ''}${copayMap.get('assistive_home')?.note_zh ? ` ${copayMap.get('assistive_home')?.note_zh}` : ''}`,
      }),
      buildPkg('respite', tier.respite_yearly_ntd, tier.citations),
    ],
  };
}

export function formatNtd(value: number): string {
  return `NT$ ${value.toLocaleString('zh-TW')}`;
}
