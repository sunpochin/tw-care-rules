import { describe, expect, it } from 'vitest';
import { RULEPACK } from '../rulepackLoader';
import {
  buildDoctorChecklistText,
  evaluateConditionNode,
  evaluateDrugRule,
} from '../nhiEvaluator';

describe('nhiEvaluator', () => {
  it('支援 all / any / not / in 三值邏輯求值', () => {
    const node = {
      op: 'all' as const,
      items: [
        { op: 'in' as const, field: 'line', values: ['second', 'third'], label_zh: '二或三線' },
        { op: 'not' as const, item: { op: 'eq' as const, field: 'is_apl', value: true, label_zh: 'APL' } },
      ],
    };

    expect(evaluateConditionNode(node, {}).status).toBe('pending');
    expect(evaluateConditionNode(node, { line: 'first' }).status).toBe('unmatched');
    expect(evaluateConditionNode(node, { line: 'second' }).status).toBe('pending');
    expect(evaluateConditionNode(node, { line: 'second', is_apl: true }).status).toBe('unmatched');
    expect(evaluateConditionNode(node, { line: 'third', is_apl: false }).status).toBe('matched');
  });

  it('Midostaurin (9.76) 正確區分前導免事審與 APL 排除', () => {
    const drug = RULEPACK.nhi_oncology.drugs.find((d) => d.id === 'midostaurin_9_76');
    expect(drug).toBeDefined();
    if (!drug) return;

    const matchedInduction = evaluateDrugRule(drug, {
      newly_diagnosed_aml: true,
      flt3_positive: true,
      is_apl: false,
      phase: 'induction_first',
    });
    const induction = matchedInduction.find((b) => b.branch.id === 'induction_no_pa');
    const cont = matchedInduction.find((b) => b.branch.id === 'continuation_pa');
    expect(induction?.status).toBe('matched');
    expect(induction?.branch.prior_auth_required).toBe(false);
    expect(cont?.status).toBe('unmatched');

    const excludedApl = evaluateDrugRule(drug, {
      newly_diagnosed_aml: true,
      flt3_positive: true,
      is_apl: true,
      phase: 'induction_first',
    });
    expect(excludedApl.every((b) => b.status === 'unmatched')).toBe(true);
  });

  it('診間提問清單輸出包含藥品、事前審查與官方來源 URL', () => {
    const drug = RULEPACK.nhi_oncology.drugs.find((d) => d.id === 'trastuzumab_9_18');
    expect(drug).toBeDefined();
    if (!drug) return;

    const evals = evaluateDrugRule(drug, {
      indication: 'early_breast_ln_pos',
      her2_positive: true,
    });
    const text = buildDoctorChecklistText(drug, evals);
    expect(text).toContain('Trastuzumab');
    expect(text).toContain('事前審查：需要');
    expect(text).toContain('pcode=L0060035');
  });

  it('正確支援 op: any 三值邏輯求值（任一 matched 即通過）', () => {
    const node = {
      op: 'any' as const,
      items: [
        { op: 'eq' as const, field: 'a', value: true, label_zh: '條件 A' },
        { op: 'eq' as const, field: 'b', value: true, label_zh: '條件 B' },
      ],
    };

    expect(evaluateConditionNode(node, {}).status).toBe('pending');
    expect(evaluateConditionNode(node, { a: false }).status).toBe('pending');
    expect(evaluateConditionNode(node, { a: false, b: false }).status).toBe('unmatched');
    expect(evaluateConditionNode(node, { a: false, b: true }).status).toBe('matched');
    expect(evaluateConditionNode(node, { a: true }).status).toBe('matched');
  });

  it('規則包涵蓋 8 個抗癌瘤藥物專章且皆可正常求值並產生提問清單', () => {
    expect(RULEPACK.nhi_oncology.drugs).toHaveLength(8);
    for (const drug of RULEPACK.nhi_oncology.drugs) {
      const evals = evaluateDrugRule(drug, {});
      expect(evals.length).toBeGreaterThan(0);
      expect(evals.every((e) => e.status === 'pending')).toBe(true);
      expect(buildDoctorChecklistText(drug, evals)).toContain(drug.section_code);
    }

    const cdk46 = RULEPACK.nhi_oncology.drugs.find((d) => d.id === 'cdk46_9_72');
    expect(cdk46).toBeDefined();
    if (!cdk46) return;
    const matched = evaluateDrugRule(cdk46, {
      patient_group: 'post_endocrine_palbo_fulv',
      hr_gt_30_her2_neg: true,
      no_visceral_crisis_no_cns: true,
      not_bone_only: true,
      prior_cdk46_or_everolimus_failed: false,
    });
    expect(matched.find((e) => e.branch.id === 'cdk46_palbo_fulvestrant')?.status).toBe('matched');
    expect(matched.find((e) => e.branch.id === 'cdk46_postmenopausal')?.status).toBe('unmatched');
  });
});
