import rawRulepack from '../generated/rulepack.json';
import { CompiledRulePackSchema, type CompiledRulePack, type SourceDocument } from './types';

// 啟動時一次性驗證編譯後規則包，若欄位契約不符立即拋錯而非靜默算出錯誤金額
export const RULEPACK: CompiledRulePack = CompiledRulePackSchema.parse(rawRulepack);

export const SOURCE_BY_ID: ReadonlyMap<string, SourceDocument> = new Map(
  RULEPACK.sources.map((src) => [src.id, src]),
);
