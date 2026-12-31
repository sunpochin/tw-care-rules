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

  it('規則包涵蓋 12 個抗癌瘤藥物專章且皆可正常求值並產生提問清單', () => {
    expect(RULEPACK.nhi_oncology.drugs).toHaveLength(12);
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

  it('CDK4/6 (9.72) 停經後分支正確檢核 115/12/1 新版 ER/PR≧1% 與停經條件（9.72.1.(5)）', () => {
    const cdk46 = RULEPACK.nhi_oncology.drugs.find((d) => d.id === 'cdk46_9_72');
    expect(cdk46).toBeDefined();
    if (!cdk46) return;

    const base = {
      patient_group: 'postmenopausal_distant',
      hr_ge_1_her2_neg: true,
      hr_gt_30_her2_neg: false,
      no_visceral_crisis_no_cns: true,
      not_bone_only: true,
      prior_cdk46_or_everolimus_failed: false,
    };

    expect(
      evaluateDrugRule(cdk46, base).find((e) => e.branch.id === 'cdk46_postmenopausal')?.status,
    ).toBe('pending');
    expect(
      evaluateDrugRule(cdk46, { ...base, postmenopausal_criteria_met: false }).find(
        (e) => e.branch.id === 'cdk46_postmenopausal',
      )?.status,
    ).toBe('unmatched');
    expect(
      evaluateDrugRule(cdk46, { ...base, postmenopausal_criteria_met: true }).find(
        (e) => e.branch.id === 'cdk46_postmenopausal',
      )?.status,
    ).toBe('matched');

    // 9.72.3 併用 fulvestrant 仍維持 ER 或 PR > 30%
    expect(
      evaluateDrugRule(cdk46, {
        ...base,
        patient_group: 'post_endocrine_palbo_fulv',
      }).find((e) => e.branch.id === 'cdk46_palbo_fulvestrant')?.status,
    ).toBe('unmatched');

    // 9.72.4 早期高復發風險乳癌輔助療法（限 ribociclib）
    expect(
      evaluateDrugRule(cdk46, {
        patient_group: 'early_high_risk_ribociclib',
        hr_gt_30_her2_neg: true,
        early_high_risk_criteria_and_prereqs: true,
        prior_cdk46_or_everolimus_failed: false,
      }).find((e) => e.branch.id === 'cdk46_early_high_risk_ribociclib')?.status,
    ).toBe('matched');
    expect(
      evaluateDrugRule(cdk46, {
        patient_group: 'early_high_risk_ribociclib',
        hr_gt_30_her2_neg: true,
        early_high_risk_criteria_and_prereqs: false,
        prior_cdk46_or_everolimus_failed: false,
      }).find((e) => e.branch.id === 'cdk46_early_high_risk_ribociclib')?.status,
    ).toBe('unmatched');
  });

  it('否定條件節點保留 op === "not" 與子節點狀態語意', () => {
    const node = {
      op: 'not' as const,
      label_zh: '須排除活動性腦轉移',
      item: {
        op: 'eq' as const,
        field: 'active_brain_metastasis',
        value: true,
        label_zh: '有活動性腦轉移',
      },
    };
    const clear = evaluateConditionNode(node, { active_brain_metastasis: false });
    expect(clear.op).toBe('not');
    expect(clear.status).toBe('matched');
    expect(clear.children[0]?.status).toBe('unmatched');

    const triggered = evaluateConditionNode(node, { active_brain_metastasis: true });
    expect(triggered.op).toBe('not');
    expect(triggered.status).toBe('unmatched');
    expect(triggered.children[0]?.status).toBe('matched');
  });

  it('新增之 4 項抗癌專章（9.106、9.115、9.126、9.129）皆可正確求值', () => {
    const sg = RULEPACK.nhi_oncology.drugs.find((d) => d.id === 'sacituzumab_govitecan_9_106');
    expect(sg).toBeDefined();
    if (sg) {
      const sgRes = evaluateDrugRule(sg, {
        is_adult: true,
        subtype: 'tnbc',
        tnbc_prior_two_systemic_and_taxane: true,
        ecog_le_1: true,
        prior_tdxd: false,
      });
      expect(sgRes.find((e) => e.branch.id === 'sg_tnbc')?.status).toBe('matched');
      expect(sgRes.find((e) => e.branch.id === 'sg_hr_pos_her2_neg')?.status).toBe('unmatched');

      // 非成人應排除兩個分支
      const sgMinor = evaluateDrugRule(sg, {
        is_adult: false,
        subtype: 'tnbc',
        tnbc_prior_two_systemic_and_taxane: true,
        ecog_le_1: true,
        prior_tdxd: false,
      });
      expect(sgMinor.find((e) => e.branch.id === 'sg_tnbc')?.status).toBe('unmatched');
      expect(sgMinor.find((e) => e.branch.id === 'sg_hr_pos_her2_neg')?.status).toBe('unmatched');

      const sgBlocked = evaluateDrugRule(sg, {
        is_adult: true,
        subtype: 'hr_pos_her2_neg',
        active_brain_metastasis: true,
        hr_pos_prior_cdk46_visceral_and_two_chemo: true,
      });
      expect(sgBlocked.find((e) => e.branch.id === 'sg_hr_pos_her2_neg')?.status).toBe('unmatched');
    }

    const tdxd = RULEPACK.nhi_oncology.drugs.find((d) => d.id === 'trastuzumab_deruxtecan_9_115');
    expect(tdxd).toBeDefined();
    if (tdxd) {
      const tdxdRes = evaluateDrugRule(tdxd, {
        her2_group: 'her2_overexpressed',
        prior_trastuzumab_taxane_and_relapse: true,
        major_visceral_metastasis: true,
        prior_tdm1_or_lapatinib: false,
      });
      expect(tdxdRes.find((e) => e.branch.id === 'tdxd_her2_pos_2l')?.status).toBe('matched');
      expect(tdxdRes.find((e) => e.branch.id === 'tdxd_her2_low_hr_neg')?.status).toBe('unmatched');

      // 可切除早期乳癌不可符合 HER2 弱陽性分支
      const tdxdEarly = evaluateDrugRule(tdxd, {
        her2_group: 'her2_low_hr_neg',
        unresectable_or_metastatic: false,
        ecog_le_1: true,
        prior_chemo_at_least_one: true,
        prior_sacituzumab: false,
      });
      expect(tdxdEarly.find((e) => e.branch.id === 'tdxd_her2_low_hr_neg')?.status).toBe('unmatched');
      const tdxdAdv = evaluateDrugRule(tdxd, {
        her2_group: 'her2_low_hr_neg',
        unresectable_or_metastatic: true,
        ecog_le_1: true,
        prior_chemo_at_least_one: true,
        prior_sacituzumab: false,
      });
      expect(tdxdAdv.find((e) => e.branch.id === 'tdxd_her2_low_hr_neg')?.status).toBe('matched');
    }

    const ami = RULEPACK.nhi_oncology.drugs.find((d) => d.id === 'amivantamab_9_126');
    expect(ami).toBeDefined();
    if (ami) {
      expect(
        evaluateDrugRule(ami, {
          nsclc_advanced: true,
          egfr_exon20_ins: true,
          first_line_with_chemo: true,
        })[0]?.status,
      ).toBe('matched');
      expect(
        evaluateDrugRule(ami, {
          nsclc_advanced: true,
          egfr_exon20_ins: false,
          first_line_with_chemo: true,
        })[0]?.status,
      ).toBe('unmatched');
    }

    const alp = RULEPACK.nhi_oncology.drugs.find((d) => d.id === 'alpelisib_9_129');
    expect(alp).toBeDefined();
    if (alp) {
      expect(
        evaluateDrugRule(alp, {
          postmenopausal_post_cdk46: true,
          hr_gt_30_her2_neg: true,
          pik3ca_mutated: true,
          prior_capivasertib: false,
        })[0]?.status,
      ).toBe('matched');
      expect(
        evaluateDrugRule(alp, {
          postmenopausal_post_cdk46: true,
          hr_gt_30_her2_neg: true,
          pik3ca_mutated: true,
          prior_capivasertib: true,
        })[0]?.status,
      ).toBe('unmatched');
      expect(
        evaluateDrugRule(alp, {
          postmenopausal_post_cdk46: true,
          hr_gt_30_her2_neg: true,
          pik3ca_mutated: false,
          prior_capivasertib: false,
        })[0]?.status,
      ).toBe('unmatched');
    }
  });
});
