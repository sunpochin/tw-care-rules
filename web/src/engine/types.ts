import { z } from 'zod';

// 以 Zod 與後端 Pydantic v2 Schema 對齊，避免前端對 JSON 匯入使用任何 as 型別斷言
export const SourceDocumentSchema = z.object({
  id: z.string(),
  pcode: z.string(),
  law_title: z.string(),
  attachment_title: z.string(),
  amended_date_roc: z.string(),
  page_url: z.string(),
  download_url: z.string(),
  local_filename: z.string(),
  sha256: z.string(),
  page_count: z.number().int().positive(),
  fetched_at_utc: z.string(),
});

export const CitationAnchorSchema = z.object({
  source_id: z.string(),
  article_or_section: z.string(),
  page_number: z.number().int().positive(),
  verbatim_quote: z.string(),
  url: z.string(),
});

export const ServiceCodeSchema = z.enum([
  'care_professional',
  'transportation',
  'assistive_home',
  'respite',
]);

export const IncomeTierSchema = z.enum(['low', 'mid_low', 'general']);

export const LtcTierQuotaSchema = z.object({
  cms_level: z.number().int().min(2).max(8),
  care_professional_monthly_ntd: z.number().int().nonnegative(),
  transportation_monthly_min_ntd: z.number().int().nonnegative(),
  transportation_monthly_max_ntd: z.number().int().nonnegative(),
  respite_yearly_ntd: z.number().int().nonnegative(),
  citations: z.array(CitationAnchorSchema),
});

export const LtcAssistiveOptionSchema = z.object({
  id: z.string(),
  label_zh: z.string(),
  quota_ntd: z.number().int().nonnegative(),
  cycle_years: z.number().int().positive(),
  summary_zh: z.string(),
  effective_note_zh: z.string().nullable().optional(),
  citations: z.array(CitationAnchorSchema),
});

export const LtcCopayEntrySchema = z.object({
  service_code: ServiceCodeSchema,
  label_zh: z.string(),
  period_label_zh: z.string(),
  low_pct: z.number().int().min(0).max(100),
  mid_low_pct: z.number().int().min(0).max(100),
  general_pct: z.number().int().min(0).max(100),
  note_zh: z.string().nullable().optional(),
  citations: z.array(CitationAnchorSchema),
});

export const LtcTransportationZoneSchema = z.object({
  zone: z.number().int().min(1).max(4),
  label_zh: z.string(),
  monthly_quota_ntd: z.number().int().nonnegative(),
  low_pct: z.number().int().min(0).max(100),
  mid_low_pct: z.number().int().min(0).max(100),
  general_pct: z.number().int().min(0).max(100),
  citations: z.array(CitationAnchorSchema),
});

export const LtcCentralRuleSetSchema = z.object({
  schema_version: z.literal('1.0'),
  effective_label_zh: z.string(),
  prior_approval_warning_zh: z.string(),
  tiers: z.array(LtcTierQuotaSchema),
  assistive_options: z.array(LtcAssistiveOptionSchema),
  copay_rates: z.array(LtcCopayEntrySchema),
  transportation_zones: z.array(LtcTransportationZoneSchema).length(4),
  notes_zh: z.array(z.string()),
});

export const LocalSubsidyProgramSchema = z.object({
  id: z.string(),
  county_zh: z.string(),
  program_name_zh: z.string(),
  verification_status: z.enum(['verified_official', 'unverified_pending_manual_dropin']),
  summary_zh: z.string(),
  eligibility_points_zh: z.array(z.string()),
  benefit_summary_zh: z.string(),
  official_url: z.string(),
  citations: z.array(CitationAnchorSchema),
});

export const LocalSubsidyRuleSetSchema = z.object({
  schema_version: z.literal('1.0'),
  status_note_zh: z.string(),
  programs: z.array(LocalSubsidyProgramSchema),
});

export type SourceDocument = z.infer<typeof SourceDocumentSchema>;
export type CitationAnchor = z.infer<typeof CitationAnchorSchema>;
export type ServiceCode = z.infer<typeof ServiceCodeSchema>;
export type IncomeTier = z.infer<typeof IncomeTierSchema>;
export type LtcTierQuota = z.infer<typeof LtcTierQuotaSchema>;
export type LtcAssistiveOption = z.infer<typeof LtcAssistiveOptionSchema>;
export type LtcCopayEntry = z.infer<typeof LtcCopayEntrySchema>;
export type LtcTransportationZone = z.infer<typeof LtcTransportationZoneSchema>;
export type LtcCentralRuleSet = z.infer<typeof LtcCentralRuleSetSchema>;

export type ConditionNode =
  | { op: 'eq'; field: string; value: string | boolean; label_zh: string }
  | { op: 'in'; field: string; values: string[]; label_zh: string }
  | { op: 'all'; items: ConditionNode[]; label_zh?: string | null | undefined }
  | { op: 'any'; items: ConditionNode[]; label_zh?: string | null | undefined }
  | { op: 'not'; item: ConditionNode; label_zh?: string | null | undefined };

export const ConditionNodeSchema: z.ZodType<ConditionNode> = z.lazy(() =>
  z.union([
    z.object({
      op: z.literal('eq'),
      field: z.string(),
      value: z.union([z.string(), z.boolean()]),
      label_zh: z.string(),
    }),
    z.object({
      op: z.literal('in'),
      field: z.string(),
      values: z.array(z.string()),
      label_zh: z.string(),
    }),
    z.object({
      op: z.literal('all'),
      items: z.array(ConditionNodeSchema),
      label_zh: z.string().nullable().optional(),
    }),
    z.object({
      op: z.literal('any'),
      items: z.array(ConditionNodeSchema),
      label_zh: z.string().nullable().optional(),
    }),
    z.object({
      op: z.literal('not'),
      item: ConditionNodeSchema,
      label_zh: z.string().nullable().optional(),
    }),
  ]),
);

export const NhiQuestionOptionSchema = z.object({
  value: z.string(),
  label_zh: z.string(),
});

export const NhiQuestionSchema = z.object({
  id: z.string(),
  prompt_zh: z.string(),
  help_zh: z.string().nullable().optional(),
  input_type: z.enum(['boolean', 'single_select']),
  options: z.array(NhiQuestionOptionSchema),
});

export const NhiEligibilityBranchSchema = z.object({
  id: z.string(),
  title_zh: z.string(),
  plain_explanation_zh: z.string(),
  prior_auth_required: z.boolean(),
  prior_auth_note_zh: z.string(),
  condition: ConditionNodeSchema,
  key_limits_zh: z.array(z.string()),
  doctor_questions_zh: z.array(z.string()),
  citations: z.array(CitationAnchorSchema),
});

export const NhiDrugRuleSchema = z.object({
  id: z.string(),
  section_code: z.string(),
  drug_generic_name: z.string(),
  drug_display_zh: z.string(),
  cancer_types_zh: z.array(z.string()),
  summary_plain_zh: z.string(),
  latest_effective_note_zh: z.string(),
  questions: z.array(NhiQuestionSchema),
  eligibility_branches: z.array(NhiEligibilityBranchSchema),
  general_doctor_questions_zh: z.array(z.string()),
  citations: z.array(CitationAnchorSchema),
});

export const NhiOncologyRuleSetSchema = z.object({
  schema_version: z.literal('1.0'),
  effective_label_zh: z.string(),
  drugs: z.array(NhiDrugRuleSchema),
});

export const MajorIllnessCategorySchema = z.object({
  category_code: z.string(),
  title_zh: z.string(),
  validity_zh: z.string(),
  summary_plain_zh: z.string(),
  citations: z.array(CitationAnchorSchema),
});

export const MajorIllnessRuleSetSchema = z.object({
  schema_version: z.literal('1.0'),
  effective_label_zh: z.string(),
  categories: z.array(MajorIllnessCategorySchema),
});

export const VerificationSummarySchema = z.object({
  strict_pdf_verified: z.boolean(),
  total_citations: z.number().int().nonnegative(),
  verified_source_count: z.number().int().nonnegative(),
  verified_at_utc: z.string(),
});

export const CompiledRulePackSchema = z.object({
  schema_version: z.literal('1.0'),
  generated_at_utc: z.string(),
  disclaimer_zh: z.string(),
  sources: z.array(SourceDocumentSchema),
  verification: VerificationSummarySchema,
  ltc: LtcCentralRuleSetSchema,
  local_subsidies: LocalSubsidyRuleSetSchema,
  nhi_oncology: NhiOncologyRuleSetSchema,
  major_illness: MajorIllnessRuleSetSchema,
});

export type NhiQuestion = z.infer<typeof NhiQuestionSchema>;
export type NhiEligibilityBranch = z.infer<typeof NhiEligibilityBranchSchema>;
export type NhiDrugRule = z.infer<typeof NhiDrugRuleSchema>;
export type MajorIllnessCategory = z.infer<typeof MajorIllnessCategorySchema>;
export type CompiledRulePack = z.infer<typeof CompiledRulePackSchema>;
