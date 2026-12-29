"""嚴格型別化的 Pydantic v2 規則與引用錨點 Schema。

所有金額、自付比例與給付條件皆必須綁定官方來源的逐字引句（CitationAnchor），
防止離線整理或後續 AI 協助更新時混入幻覺或過期數字。
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    """禁止未知欄位，確保規則檔與前端編譯產物契約完全一致。"""

    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceDocument(StrictModel):
    """官方來源文件與 SHA-256 雜湊清單。"""

    id: str = Field(min_length=1)
    pcode: str = Field(min_length=1)
    law_title: str = Field(min_length=1)
    attachment_title: str = Field(min_length=1)
    amended_date_roc: str = Field(min_length=1)
    page_url: str = Field(pattern=r"^https?://")
    download_url: str = Field(pattern=r"^https?://")
    local_filename: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    page_count: int = Field(ge=1)
    fetched_at_utc: str = Field(min_length=1)

    @field_validator("local_filename")
    @classmethod
    def _validate_safe_filename(cls, value: str) -> str:
        # 防止 manifest.json 被竄改填入 .. 或絕對路徑而讀取 raw_dir 以外的檔案
        if value in (".", "..") or "/" in value or "\\" in value or Path(value).name != value:
            raise ValueError(f"local_filename 必須為單一安全檔名，不可含路徑分隔符或 '..'：{value!r}")
        return value


class CitationAnchor(StrictModel):
    """逐字引用錨點；離線驗證器會對照原始 PDF 指定頁碼檢查引句是否存在。"""

    source_id: str = Field(min_length=1)
    article_or_section: str = Field(min_length=1)
    page_number: int = Field(ge=1)
    verbatim_quote: str = Field(min_length=6)
    url: str = Field(pattern=r"^https?://")

    @field_validator("verbatim_quote")
    @classmethod
    def _validate_non_whitespace_quote(cls, value: str) -> str:
        # 正規化會移除空白，若只檢查原始長度可能放行純空白引句（空字串永遠命中任何頁）
        compact = "".join(value.split())
        if len(compact) < 6:
            raise ValueError(f"verbatim_quote 扣除空白後至少須 6 字元，實際 {len(compact)} 字元：{value!r}")
        return value


# ---------- 長照與地方補助（Module A） ----------

ServiceCode = Literal["care_professional", "transportation", "assistive_home", "respite"]
IncomeTier = Literal["low", "mid_low", "general"]


class LtcTierQuota(StrictModel):
    """單一 CMS 長照需要等級（2–8 級）的四包錢官方額度。"""

    cms_level: int = Field(ge=2, le=8)
    care_professional_monthly_ntd: int = Field(ge=0)
    # 交通接送依區域分區不同（附表三），此處明確保存最低與最高區間或單一額度避免失真
    transportation_monthly_min_ntd: int = Field(ge=0)
    transportation_monthly_max_ntd: int = Field(ge=0)
    respite_yearly_ntd: int = Field(ge=0)
    citations: list[CitationAnchor] = Field(min_length=1)


class LtcAssistiveOption(StrictModel):
    """輔具及居家無障礙環境改善之可選額度方案（一般方案 vs. 智慧科技輔具方案）。"""

    id: str = Field(min_length=1)
    label_zh: str = Field(min_length=1)
    quota_ntd: int = Field(ge=0)
    cycle_years: int = Field(ge=1)
    summary_zh: str = Field(min_length=1)
    effective_note_zh: str | None = None
    citations: list[CitationAnchor] = Field(min_length=1)


class LtcCopayEntry(StrictModel):
    """特定長照服務類別於各身分別的法定部分負擔比率（0–100）。"""

    service_code: ServiceCode
    label_zh: str = Field(min_length=1)
    period_label_zh: str = Field(min_length=1)
    low_pct: int = Field(ge=0, le=100)
    mid_low_pct: int = Field(ge=0, le=100)
    general_pct: int = Field(ge=0, le=100)
    # 交通接送依偏遠／一般區域可能有不同比率，以附註清楚提示
    note_zh: str | None = None
    citations: list[CitationAnchor] = Field(min_length=1)


class LtcTransportationZone(StrictModel):
    """交通接送服務（D 碼）依附表二、附表五之四分區額度與部分負擔比率。"""

    zone: int = Field(ge=1, le=4)
    label_zh: str = Field(min_length=1)
    monthly_quota_ntd: int = Field(ge=0)
    low_pct: int = Field(ge=0, le=100)
    mid_low_pct: int = Field(ge=0, le=100)
    general_pct: int = Field(ge=0, le=100)
    citations: list[CitationAnchor] = Field(min_length=1)


class LtcCentralRuleSet(StrictModel):
    """中央《長期照顧服務申請及給付辦法》（L0070059）結構化規則集。"""

    schema_version: Literal["1.0"] = "1.0"
    effective_label_zh: str = Field(min_length=1)
    prior_approval_warning_zh: str = Field(min_length=1)
    tiers: list[LtcTierQuota] = Field(min_length=7, max_length=7)
    assistive_options: list[LtcAssistiveOption] = Field(min_length=1)
    copay_rates: list[LtcCopayEntry] = Field(min_length=1)
    transportation_zones: list[LtcTransportationZone] = Field(min_length=4, max_length=4)
    notes_zh: list[str] = Field(default_factory=list)


class LocalSubsidyProgram(StrictModel):
    """各縣市地方加碼補助（如敬老假牙）；僅收錄已完成官方來源驗證之項目。"""

    id: str = Field(min_length=1)
    county_zh: str = Field(min_length=1)
    program_name_zh: str = Field(min_length=1)
    verification_status: Literal["verified_official", "unverified_pending_manual_dropin"]
    summary_zh: str = Field(min_length=1)
    eligibility_points_zh: list[str] = Field(default_factory=list)
    benefit_summary_zh: str = Field(min_length=1)
    official_url: str = Field(pattern=r"^https?://")
    citations: list[CitationAnchor] = Field(default_factory=list)


class LocalSubsidyRuleSet(StrictModel):
    """地方補助規則集合；無法自動抓到官方來源時誠實保留空陣列並標記狀態。"""

    schema_version: Literal["1.0"] = "1.0"
    status_note_zh: str = Field(min_length=1)
    programs: list[LocalSubsidyProgram] = Field(default_factory=list)


# ---------- 健保給付規定與重大傷病（Module B） ----------


class ConditionEq(StrictModel):
    op: Literal["eq"]
    field: str = Field(min_length=1)
    value: Union[str, bool]
    label_zh: str = Field(min_length=1)


class ConditionIn(StrictModel):
    op: Literal["in"]
    field: str = Field(min_length=1)
    values: list[str] = Field(min_length=1)
    label_zh: str = Field(min_length=1)


class ConditionAll(StrictModel):
    op: Literal["all"]
    items: list[ConditionNode] = Field(min_length=1)
    label_zh: str | None = None


class ConditionAny(StrictModel):
    op: Literal["any"]
    items: list[ConditionNode] = Field(min_length=1)
    label_zh: str | None = None


class ConditionNot(StrictModel):
    op: Literal["not"]
    item: ConditionNode
    label_zh: str | None = None


ConditionNode = Annotated[
    Union[ConditionEq, ConditionIn, ConditionAll, ConditionAny, ConditionNot],
    Field(discriminator="op"),
]

# 重建遞迴模型確保 Pydantic v2 前向參考正確解析
ConditionAll.model_rebuild()
ConditionAny.model_rebuild()
ConditionNot.model_rebuild()


class NhiQuestionOption(StrictModel):
    value: str = Field(min_length=1)
    label_zh: str = Field(min_length=1)


class NhiQuestion(StrictModel):
    """互動條件樹提問項目（純前端狀態，不會送往任何後端）。"""

    id: str = Field(min_length=1)
    prompt_zh: str = Field(min_length=1)
    help_zh: str | None = None
    input_type: Literal["boolean", "single_select"]
    options: list[NhiQuestionOption] = Field(default_factory=list)


class NhiEligibilityBranch(StrictModel):
    """單一健保給付情境分支（例如第一線、第二線或特定基因突變）。"""

    id: str = Field(min_length=1)
    title_zh: str = Field(min_length=1)
    plain_explanation_zh: str = Field(min_length=1)
    prior_auth_required: bool
    prior_auth_note_zh: str = Field(min_length=1)
    condition: ConditionNode
    key_limits_zh: list[str] = Field(default_factory=list)
    doctor_questions_zh: list[str] = Field(min_length=1)
    citations: list[CitationAnchor] = Field(min_length=1)


class NhiDrugRule(StrictModel):
    """健保第 9 節抗癌瘤藥物之單一藥品規則卡片。"""

    id: str = Field(min_length=1)
    section_code: str = Field(min_length=1)
    drug_generic_name: str = Field(min_length=1)
    drug_display_zh: str = Field(min_length=1)
    cancer_types_zh: list[str] = Field(min_length=1)
    summary_plain_zh: str = Field(min_length=1)
    latest_effective_note_zh: str = Field(min_length=1)
    questions: list[NhiQuestion] = Field(min_length=1)
    eligibility_branches: list[NhiEligibilityBranch] = Field(min_length=1)
    general_doctor_questions_zh: list[str] = Field(default_factory=list)
    citations: list[CitationAnchor] = Field(min_length=1)


class NhiOncologyRuleSet(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    effective_label_zh: str = Field(min_length=1)
    drugs: list[NhiDrugRule] = Field(min_length=1)


class MajorIllnessCategory(StrictModel):
    """全民健康保險重大傷病項目及其證明有效期限（L0060015 附表一）。"""

    category_code: str = Field(min_length=1)
    title_zh: str = Field(min_length=1)
    validity_zh: str = Field(min_length=1)
    summary_plain_zh: str = Field(min_length=1)
    citations: list[CitationAnchor] = Field(min_length=1)


class MajorIllnessRuleSet(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    effective_label_zh: str = Field(min_length=1)
    categories: list[MajorIllnessCategory] = Field(min_length=1)


# ---------- 編譯輸出給純靜態前端的完整規則包 ----------


class VerificationSummary(StrictModel):
    strict_pdf_verified: bool
    total_citations: int = Field(ge=0)
    verified_source_count: int = Field(ge=0)
    verified_at_utc: str = Field(min_length=1)


class CompiledRulePack(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    generated_at_utc: str = Field(min_length=1)
    disclaimer_zh: str = Field(min_length=1)
    sources: list[SourceDocument] = Field(min_length=1)
    verification: VerificationSummary
    ltc: LtcCentralRuleSet
    local_subsidies: LocalSubsidyRuleSet
    nhi_oncology: NhiOncologyRuleSet
    major_illness: MajorIllnessRuleSet
