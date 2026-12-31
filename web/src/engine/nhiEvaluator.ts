import type { ConditionNode, NhiDrugRule, NhiEligibilityBranch } from './types';

export type AnswerValue = string | boolean;
export type AnswerMap = Record<string, AnswerValue | undefined>;
export type TriState = 'matched' | 'unmatched' | 'pending';

export interface ConditionEvaluation {
  op: ConditionNode['op'];
  status: TriState;
  labelZh: string;
  children: ConditionEvaluation[];
}

export interface BranchEvaluation {
  branch: NhiEligibilityBranch;
  status: TriState;
  detail: ConditionEvaluation;
}

/**
 * 採用三值邏輯（matched / unmatched / pending）遞迴求值：
 * 即使使用者尚未填完所有題目，只要已明確違反任一必要條件（AND），
 * 就會立即提示不符；反之尚未回答的部分則清楚標示「待確認」。
 */
export function evaluateConditionNode(node: ConditionNode, answers: AnswerMap): ConditionEvaluation {
  switch (node.op) {
    case 'eq': {
      const actual = answers[node.field];
      const status: TriState =
        actual === undefined ? 'pending' : actual === node.value ? 'matched' : 'unmatched';
      return { op: node.op, status, labelZh: node.label_zh, children: [] };
    }
    case 'in': {
      const actual = answers[node.field];
      if (actual === undefined) {
        return { op: node.op, status: 'pending', labelZh: node.label_zh, children: [] };
      }
      const status: TriState =
        typeof actual === 'string' && node.values.includes(actual) ? 'matched' : 'unmatched';
      return { op: node.op, status, labelZh: node.label_zh, children: [] };
    }
    case 'not': {
      const child = evaluateConditionNode(node.item, answers);
      const status: TriState =
        child.status === 'pending'
          ? 'pending'
          : child.status === 'matched'
            ? 'unmatched'
            : 'matched';
      return {
        op: node.op,
        status,
        labelZh: node.label_zh ?? '須排除以下條件',
        children: [child],
      };
    }
    case 'all': {
      const children = node.items.map((item) => evaluateConditionNode(item, answers));
      let status: TriState = 'matched';
      if (children.some((c) => c.status === 'unmatched')) {
        status = 'unmatched';
      } else if (children.some((c) => c.status === 'pending')) {
        status = 'pending';
      }
      return {
        op: node.op,
        status,
        labelZh: node.label_zh ?? '須同時符合以下條件',
        children,
      };
    }
    case 'any': {
      const children = node.items.map((item) => evaluateConditionNode(item, answers));
      let status: TriState = 'unmatched';
      if (children.some((c) => c.status === 'matched')) {
        status = 'matched';
      } else if (children.some((c) => c.status === 'pending')) {
        status = 'pending';
      }
      return {
        op: node.op,
        status,
        labelZh: node.label_zh ?? '符合以下任一條件',
        children,
      };
    }
  }
}

export function evaluateDrugRule(drug: NhiDrugRule, answers: AnswerMap): BranchEvaluation[] {
  return drug.eligibility_branches.map((branch) => ({
    branch,
    ...(() => {
      const detail = evaluateConditionNode(branch.condition, answers);
      return { status: detail.status, detail };
    })(),
  }));
}

/**
 * 產生可直接複製帶去診間詢問主治醫師的純文字清單（不含任何個資）。
 */
export function buildDoctorChecklistText(
  drug: NhiDrugRule,
  evaluations: BranchEvaluation[],
): string {
  const matched = evaluations.filter((e) => e.status === 'matched');
  const pending = evaluations.filter((e) => e.status === 'pending');

  const lines: string[] = [
    `【診間提問清單】${drug.drug_display_zh}（健保藥品給付規定 ${drug.section_code}）`,
    `提醒：本清單依全國法規資料庫公開條文整理，非醫療診斷，請與主治醫師確認。`,
    '',
  ];

  const targets = matched.length > 0 ? matched : pending.length > 0 ? pending : evaluations.slice(0, 1);
  if (matched.length > 0) {
    lines.push('目前已勾選條件較接近之給付情境：');
  } else if (pending.length > 0) {
    lines.push('尚有條件待與醫師確認之給付情境：');
  } else {
    lines.push('建議進一步與醫師確認是否另有例外或替代給付：');
  }

  for (const item of targets) {
    lines.push(`- ${item.branch.title_zh}（事前審查：${item.branch.prior_auth_required ? '需要' : '依條文規定辦理'}）`);
  }

  lines.push('', '建議詢問醫師的問題：');
  const uniqueQuestions = new Set<string>();
  for (const item of targets) {
    for (const q of item.branch.doctor_questions_zh) {
      uniqueQuestions.add(q);
    }
  }
  for (const q of drug.general_doctor_questions_zh) {
    uniqueQuestions.add(q);
  }

  let idx = 1;
  for (const q of uniqueQuestions) {
    lines.push(`${idx}. ${q}`);
    idx += 1;
  }

  lines.push('', `參考法規：https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0060035`);
  return lines.join('\n');
}
