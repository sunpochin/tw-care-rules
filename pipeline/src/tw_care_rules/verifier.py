"""規則 Schema 與 PDF 逐字引用錨點驗證器。

雙層防線：
1. 結構檢查（CI 必跑）：Pydantic v2 嚴格驗證、AST 欄位引用完整性、無重複 ID、來源 ID 合法。
2. 逐字 PDF 檢查（本地與嚴格驗證必跑）：每一條 CitationAnchor.verbatim_quote 經空白正規化後，
   必須逐字出現在所標記的原始官方 PDF 頁碼（嚴格匹配指定頁）。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from tw_care_rules.fetcher import load_manifest
from tw_care_rules.pdf_extractor import extract_pdf_pages_dual, normalize_for_match
from tw_care_rules.schemas import (
    CitationAnchor,
    ConditionNode,
    LocalSubsidyRuleSet,
    LtcCentralRuleSet,
    MajorIllnessRuleSet,
    NhiOncologyRuleSet,
    SourceDocument,
)


@dataclass(frozen=True)
class LoadedRules:
    ltc: LtcCentralRuleSet
    local_subsidies: LocalSubsidyRuleSet
    nhi_oncology: NhiOncologyRuleSet
    major_illness: MajorIllnessRuleSet


@dataclass
class VerificationReport:
    total_citations: int = 0
    pdf_checked_citations: int = 0
    strict_pdf_verified: bool = False
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def load_rules(rules_dir: Path) -> LoadedRules:
    """從 rules/ 載入並透過 Pydantic v2 驗證所有 JSON 規則檔。"""
    ltc = LtcCentralRuleSet.model_validate(
        json.loads((rules_dir / "ltc_central.json").read_text(encoding="utf-8"))
    )
    local_subsidies = LocalSubsidyRuleSet.model_validate(
        json.loads((rules_dir / "local_subsidies.json").read_text(encoding="utf-8"))
    )
    nhi_oncology = NhiOncologyRuleSet.model_validate(
        json.loads((rules_dir / "nhi_section9_oncology.json").read_text(encoding="utf-8"))
    )
    major_illness = MajorIllnessRuleSet.model_validate(
        json.loads((rules_dir / "nhi_major_illness.json").read_text(encoding="utf-8"))
    )
    return LoadedRules(
        ltc=ltc,
        local_subsidies=local_subsidies,
        nhi_oncology=nhi_oncology,
        major_illness=major_illness,
    )


def _collect_ast_fields(node: ConditionNode) -> set[str]:
    if node.op in ("eq", "in"):
        return {node.field}
    if node.op == "not":
        return _collect_ast_fields(node.item)
    fields: set[str] = set()
    for child in node.items:
        fields.update(_collect_ast_fields(child))
    return fields


def _validate_ast_values(
    node: ConditionNode,
    question_map: dict[str, tuple[str, set[str]]],
    context: str,
    errors: list[str],
) -> None:
    if node.op == "eq":
        meta = question_map.get(node.field)
        if meta is None:
            errors.append(f"{context}: 條件引用了不存在的提問 ID `{node.field}`")
            return
        input_type, options = meta
        if input_type == "boolean" and not isinstance(node.value, bool):
            errors.append(f"{context}: 布林題 `{node.field}` 的比對值必須為 bool")
        if input_type == "single_select" and (not isinstance(node.value, str) or node.value not in options):
            errors.append(f"{context}: 單選題 `{node.field}` 的比對值 `{node.value}` 不在選項內")
    elif node.op == "in":
        meta = question_map.get(node.field)
        if meta is None:
            errors.append(f"{context}: 條件引用了不存在的提問 ID `{node.field}`")
            return
        input_type, options = meta
        if input_type != "single_select":
            errors.append(f"{context}: `in` 條件僅支援 single_select 題，不可用於 `{node.field}` ({input_type})")
            return
        for val in node.values:
            if val not in options:
                errors.append(f"{context}: 單選題 `{node.field}` 的 in 值 `{val}` 不在選項內")
    elif node.op == "not":
        _validate_ast_values(node.item, question_map, context, errors)
    else:
        for child in node.items:
            _validate_ast_values(child, question_map, context, errors)


def resolve_safe_pdf_path(raw_dir: Path, local_filename: str) -> Path:
    """確保 manifest 內的檔名解析後仍嚴格位於 raw_dir 內，防範路徑穿越。"""
    raw_root = raw_dir.resolve()
    candidate = (raw_root / local_filename).resolve()
    if not candidate.is_relative_to(raw_root) or candidate == raw_root:
        raise ValueError(f"拒絕讀取 raw_dir 以外的檔案：{local_filename!r}")
    return candidate


def collect_all_citations(rules: LoadedRules) -> list[tuple[str, CitationAnchor]]:
    """彙整所有規則內的 CitationAnchor，附帶人類可讀的位置標籤。"""
    collected: list[tuple[str, CitationAnchor]] = []
    for tier in rules.ltc.tiers:
        for c in tier.citations:
            collected.append((f"ltc.tier.CMS{tier.cms_level}", c))
    for opt in rules.ltc.assistive_options:
        for c in opt.citations:
            collected.append((f"ltc.assistive.{opt.id}", c))
    for entry in rules.ltc.copay_rates:
        for c in entry.citations:
            collected.append((f"ltc.copay.{entry.service_code}", c))
    for zone in rules.ltc.transportation_zones:
        for c in zone.citations:
            collected.append((f"ltc.transportation_zone.{zone.zone}", c))
    for prog in rules.local_subsidies.programs:
        for c in prog.citations:
            collected.append((f"local.{prog.id}", c))
    for drug in rules.nhi_oncology.drugs:
        for c in drug.citations:
            collected.append((f"nhi.drug.{drug.id}", c))
        for branch in drug.eligibility_branches:
            for c in branch.citations:
                collected.append((f"nhi.drug.{drug.id}.branch.{branch.id}", c))
    for cat in rules.major_illness.categories:
        for c in cat.citations:
            collected.append((f"major_illness.{cat.category_code}", c))
    return collected


def verify_rules(
    rules_dir: Path,
    raw_dir: Path | None = None,
    strict_pdf: bool = False,
) -> VerificationReport:
    """驗證所有規則檔的結構一致性與（若有 PDF 或開啟 strict_pdf 時）逐字原文存在性。"""
    report = VerificationReport()
    rules = load_rules(rules_dir)

    # 1. 檢查 CMS 2–8 級與交通接送 1–4 區齊全且無重複
    cms_levels = [t.cms_level for t in rules.ltc.tiers]
    if sorted(cms_levels) != [2, 3, 4, 5, 6, 7, 8]:
        report.errors.append(f"ltc.tiers 必須完整涵蓋 CMS 2–8 級，實際：{cms_levels}")
    transport_zones = [z.zone for z in rules.ltc.transportation_zones]
    if sorted(transport_zones) != [1, 2, 3, 4]:
        report.errors.append(f"ltc.transportation_zones 必須完整涵蓋第 1–4 區，實際：{transport_zones}")

    # 2. 檢查健保藥品 ID、提問 ID、AST 條件值一致性
    seen_drugs: set[str] = set()
    for drug in rules.nhi_oncology.drugs:
        if drug.id in seen_drugs:
            report.errors.append(f"重複的藥品 ID：`{drug.id}`")
        seen_drugs.add(drug.id)

        question_map: dict[str, tuple[str, set[str]]] = {}
        for q in drug.questions:
            if q.id in question_map:
                report.errors.append(f"藥品 `{drug.id}` 有重複的提問 ID：`{q.id}`")
            if q.input_type == "single_select" and len(q.options) < 2:
                report.errors.append(f"藥品 `{drug.id}` 單選題 `{q.id}` 至少需要 2 個選項")
            question_map[q.id] = (q.input_type, {o.value for o in q.options})

        seen_branches: set[str] = set()
        for branch in drug.eligibility_branches:
            if branch.id in seen_branches:
                report.errors.append(f"藥品 `{drug.id}` 有重複的分支 ID：`{branch.id}`")
            seen_branches.add(branch.id)
            _validate_ast_values(
                branch.condition,
                question_map,
                f"nhi.drug.{drug.id}.branch.{branch.id}",
                report.errors,
            )
            referenced = _collect_ast_fields(branch.condition)
            if not referenced:
                report.errors.append(f"nhi.drug.{drug.id}.branch.{branch.id}: 條件樹未引用任何欄位")

    # 3. 檢查所有地方補助若標示 verified_official 必須附引句
    for prog in rules.local_subsidies.programs:
        if prog.verification_status == "verified_official" and not prog.citations:
            report.errors.append(f"local.{prog.id}: 標記 verified_official 但缺少 citations")

    citations = collect_all_citations(rules)
    report.total_citations = len(citations)

    # 4. PDF 逐字引句檢查
    should_check_pdf = strict_pdf or (
        raw_dir is not None and (raw_dir / "manifest.json").exists()
    )
    if should_check_pdf:
        if raw_dir is None:
            report.errors.append("啟用 strict_pdf 時必須指定 raw_dir")
            return report
        sources = load_manifest(raw_dir)
        source_map: dict[str, SourceDocument] = {s.id: s for s in sources}
        pages_cache: dict[str, list[tuple[str, ...]]] = {}
        invalid_sources: set[str] = set()

        for loc, anchor in citations:
            source = source_map.get(anchor.source_id)
            if source is None:
                report.errors.append(f"{loc}: 未知的 source_id `{anchor.source_id}`")
                continue

            if anchor.url != source.page_url:
                report.errors.append(
                    f"{loc}: 引用 URL 與 manifest 來源不一致（anchor={anchor.url!r}, source={source.page_url!r}）"
                )
                continue

            if source.id in invalid_sources:
                continue

            if source.id not in pages_cache:
                try:
                    pdf_path = resolve_safe_pdf_path(raw_dir, source.local_filename)
                except ValueError as exc:
                    report.errors.append(f"{loc}: {exc}")
                    invalid_sources.add(source.id)
                    continue
                if not pdf_path.exists():
                    report.errors.append(f"{loc}: 找不到原始 PDF 檔 `{pdf_path}`")
                    invalid_sources.add(source.id)
                    continue
                # 驗證原始 PDF 檔案雜湊與頁數，避免檔案遭替換或損毀卻仍沿用舊 manifest 通過
                actual_sha256 = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
                if actual_sha256 != source.sha256:
                    report.errors.append(
                        f"{loc}: `{source.local_filename}` SHA-256 不符（manifest={source.sha256[:12]}..., actual={actual_sha256[:12]}...）"
                    )
                    invalid_sources.add(source.id)
                    continue
                extracted_pages = extract_pdf_pages_dual(pdf_path)
                if len(extracted_pages) != source.page_count:
                    report.errors.append(
                        f"{loc}: `{source.local_filename}` 頁數不符（manifest={source.page_count}, actual={len(extracted_pages)}）"
                    )
                    invalid_sources.add(source.id)
                    continue
                pages_cache[source.id] = [
                    tuple(normalize_for_match(variant) for variant in variants)
                    for variants in extracted_pages
                ]

            pages = pages_cache[source.id]
            if anchor.page_number > len(pages):
                report.errors.append(
                    f"{loc}: page_number {anchor.page_number} 超出 `{source.local_filename}` 總頁數 {len(pages)}"
                )
                continue

            needle = normalize_for_match(anchor.verbatim_quote)
            if len(needle) < 6:
                report.errors.append(
                    f"{loc}: verbatim_quote 正規化後長度不足 6 字元：{anchor.verbatim_quote!r}"
                )
                continue
            target_page_variants = pages[anchor.page_number - 1]
            report.pdf_checked_citations += 1
            if not any(needle in variant for variant in target_page_variants):
                # 主動提醒實際落在哪一頁，方便修訂而不放寬嚴格檢查
                found_pages = [
                    i + 1
                    for i, variants in enumerate(pages)
                    if any(needle in variant for variant in variants)
                ]
                hint = f"（實際出現在第 {found_pages} 頁）" if found_pages else "（整份 PDF 皆未找到完全相符文字）"
                report.errors.append(
                    f"{loc}: 第 {anchor.page_number} 頁找不到逐字引句 {anchor.verbatim_quote!r} {hint}"
                )

        if report.ok and report.pdf_checked_citations == report.total_citations:
            report.strict_pdf_verified = True

    return report
