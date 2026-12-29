"""編譯已驗證的規則檔與官方來源清單為前端純靜態 rulepack.json。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from tw_care_rules.fetcher import load_manifest
from tw_care_rules.schemas import CompiledRulePack, VerificationSummary
from tw_care_rules.verifier import load_rules, verify_rules

DISCLAIMER_ZH = (
    "本工具僅協助民眾閱讀政府公開法規與整理就醫／申請提問清單，不構成醫療診斷、用藥建議或補助核定保證。"
    "實際健保給付與補助金額，請以主治醫師評估、中央健康保險署及各縣市主管機關最新核定為準。"
)


def compile_rulepack(
    rules_dir: Path,
    raw_dir: Path,
    output_path: Path,
    strict_pdf: bool = True,
) -> CompiledRulePack:
    """先執行嚴格驗證，通過後才輸出 rulepack.json，杜絕未驗證規則流入前端。"""
    report = verify_rules(rules_dir=rules_dir, raw_dir=raw_dir, strict_pdf=strict_pdf)
    if not report.ok:
        joined = "\n".join(f"  - {err}" for err in report.errors)
        raise ValueError(f"規則驗證未通過，拒絕編譯前端規則包：\n{joined}")

    rules = load_rules(rules_dir)
    sources = load_manifest(raw_dir)
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    pack = CompiledRulePack(
        generated_at_utc=now_utc,
        disclaimer_zh=DISCLAIMER_ZH,
        sources=sources,
        verification=VerificationSummary(
            strict_pdf_verified=report.strict_pdf_verified,
            total_citations=report.total_citations,
            verified_source_count=len(sources),
            verified_at_utc=now_utc,
        ),
        ltc=rules.ltc,
        local_subsidies=rules.local_subsidies,
        nhi_oncology=rules.nhi_oncology,
        major_illness=rules.major_illness,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(pack.model_dump(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return pack
