"""tw-care-rules 離線驗證與編譯管線單元測試。"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from tw_care_rules.compiler import compile_rulepack
from tw_care_rules.pdf_extractor import normalize_for_match
from tw_care_rules.schemas import CitationAnchor, CompiledRulePack, SourceDocument
from tw_care_rules.verifier import load_rules, verify_rules

REPO_ROOT = Path(__file__).resolve().parents[2]
RULES_DIR = REPO_ROOT / "rules"


def _copy_rules(dst: Path) -> Path:
    target = dst / "rules"
    shutil.copytree(RULES_DIR, target)
    return target


def _write_minimal_pdf(pdf_path: Path, page_texts: list[str]) -> None:
    """建立含文字串流之最小有效 PDF（供測試逐字比對與竄改攔截）。"""
    # 使用 pypdf 建立空白頁較難嵌入 Unicode 文字，因此以極簡 ASCII PDF 驗證引擎核心邏輯
    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{3 + i * 2} 0 R" for i in range(len(page_texts)))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_texts)} >>".encode())

    font_obj_num = 3 + len(page_texts) * 2
    for i, txt in enumerate(page_texts):
        content_num = 4 + i * 2
        safe = txt.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1")
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_obj_num} 0 R >> >> "
            f"/Contents {content_num} 0 R >>"
        ).encode()
        content_obj = (
            f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"
        )
        objects.append(page_dict)
        objects.append(content_obj)
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    chunks = [b"%PDF-1.4\n"]
    offsets = [0]
    for idx, body in enumerate(objects, start=1):
        offsets.append(sum(len(c) for c in chunks))
        chunks.append(f"{idx} 0 obj\n".encode() + body + b"\nendobj\n")

    xref_pos = sum(len(c) for c in chunks)
    chunks.append(f"xref\n0 {len(objects) + 1}\n".encode())
    chunks.append(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        chunks.append(f"{off:010d} 00000 n \n".encode())
    chunks.append(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    pdf_path.write_bytes(b"".join(chunks))


def test_normalize_for_match_handles_cjk_wrapping_and_nfkc() -> None:
    raw = "第二級\n  10,020   元（IHC　3+）"
    assert normalize_for_match(raw) == "第二級10,020元(IHC3+)"


def test_committed_rules_pass_schema_and_ast_verification() -> None:
    report = verify_rules(rules_dir=RULES_DIR, raw_dir=None, strict_pdf=False)
    assert report.ok, report.errors
    assert report.total_citations >= 50


def test_schema_forbids_extra_fields() -> None:
    with pytest.raises(ValidationError):
        CitationAnchor.model_validate(
            {
                "source_id": "s1",
                "article_or_section": "1.1",
                "page_number": 1,
                "verbatim_quote": "1234567",
                "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
                "hallucinated_extra": "nope",
            }
        )


def test_verifier_rejects_missing_cms_level(tmp_path: Path) -> None:
    rules = _copy_rules(tmp_path)
    ltc_path = rules / "ltc_central.json"
    data = json.loads(ltc_path.read_text(encoding="utf-8"))
    data["tiers"] = data["tiers"][:-1]  # 移除 CMS 第 8 級
    ltc_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(ValidationError):
        verify_rules(rules_dir=rules, strict_pdf=False)


def test_verifier_rejects_unknown_question_id_in_ast(tmp_path: Path) -> None:
    rules = _copy_rules(tmp_path)
    nhi_path = rules / "nhi_section9_oncology.json"
    data = json.loads(nhi_path.read_text(encoding="utf-8"))
    data["drugs"][0]["eligibility_branches"][0]["condition"]["items"].append(
        {
            "op": "eq",
            "field": "nonexistent_biomarker",
            "value": True,
            "label_zh": "不存在的提問",
        }
    )
    nhi_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    report = verify_rules(rules_dir=rules, strict_pdf=False)
    assert not report.ok
    assert any("nonexistent_biomarker" in err for err in report.errors)


def test_verifier_rejects_tampered_quote_and_wrong_page(tmp_path: Path) -> None:
    rules = _copy_rules(tmp_path)
    raw = tmp_path / "raw"
    raw.mkdir()

    # 只保留 1 筆使用自建 ASCII PDF 的測試引句，隔離外部下載依賴
    ltc_path = rules / "ltc_central.json"
    ltc_data = json.loads(ltc_path.read_text(encoding="utf-8"))
    for tier in ltc_data["tiers"]:
        tier["citations"] = [
            {
                "source_id": "mock_pdf",
                "article_or_section": "Table 2",
                "page_number": 1,
                "verbatim_quote": "CMS LEVEL QUOTA 99999",
                "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
            }
        ]
    ltc_data["assistive_options"] = [ltc_data["assistive_options"][0]]
    ltc_data["assistive_options"][0]["citations"] = [ltc_data["tiers"][0]["citations"][0]]
    ltc_data["copay_rates"] = [ltc_data["copay_rates"][0]]
    ltc_data["copay_rates"][0]["citations"] = [ltc_data["tiers"][0]["citations"][0]]
    ltc_path.write_text(json.dumps(ltc_data, ensure_ascii=False), encoding="utf-8")

    # 精簡其他檔引句以單獨測試 PDF 驗證邏輯
    nhi_path = rules / "nhi_section9_oncology.json"
    nhi_data = json.loads(nhi_path.read_text(encoding="utf-8"))
    nhi_data["drugs"] = [nhi_data["drugs"][0]]
    nhi_data["drugs"][0]["citations"] = [ltc_data["tiers"][0]["citations"][0]]
    nhi_data["drugs"][0]["eligibility_branches"] = [nhi_data["drugs"][0]["eligibility_branches"][0]]
    nhi_data["drugs"][0]["eligibility_branches"][0]["citations"] = [ltc_data["tiers"][0]["citations"][0]]
    nhi_path.write_text(json.dumps(nhi_data, ensure_ascii=False), encoding="utf-8")

    mi_path = rules / "nhi_major_illness.json"
    mi_data = json.loads(mi_path.read_text(encoding="utf-8"))
    mi_data["categories"] = [mi_data["categories"][0]]
    mi_data["categories"][0]["citations"] = [
        {
            "source_id": "mock_pdf",
            "article_or_section": "Sec 1",
            "page_number": 1,
            "verbatim_quote": "REAL CLAUSE ON PAGE TWO",
            "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0060015",
        }
    ]
    mi_path.write_text(json.dumps(mi_data, ensure_ascii=False), encoding="utf-8")

    _write_minimal_pdf(raw / "mock.pdf", ["HEADER ONLY PAGE ONE", "REAL CLAUSE ON PAGE TWO"])
    mock_sha256 = hashlib.sha256((raw / "mock.pdf").read_bytes()).hexdigest()
    manifest = [
        {
            "id": "mock_pdf",
            "pcode": "MOCK",
            "law_title": "Mock",
            "attachment_title": "Mock.pdf",
            "amended_date_roc": "115/01/01",
            "page_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
            "download_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
            "local_filename": "mock.pdf",
            "sha256": mock_sha256,
            "page_count": 2,
            "fetched_at_utc": "2026-12-30T00:00:00Z",
        }
    ]
    (raw / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    # 補齊最小 transportation_zones 使用 mock_pdf，確保焦點僅測引用比對
    ltc_data["transportation_zones"] = [
        {**z, "citations": [ltc_data["tiers"][0]["citations"][0]]}
        for z in ltc_data["transportation_zones"]
    ]
    ltc_path.write_text(json.dumps(ltc_data, ensure_ascii=False), encoding="utf-8")

    report = verify_rules(rules_dir=rules, raw_dir=raw, strict_pdf=True)
    assert not report.ok
    assert any("找不到逐字引句 'CMS LEVEL QUOTA 99999'" in err for err in report.errors)
    assert any("實際出現在第 [2] 頁" in err for err in report.errors)

    with pytest.raises(ValueError, match="拒絕編譯前端規則包"):
        compile_rulepack(rules_dir=rules, raw_dir=raw, output_path=tmp_path / "out.json", strict_pdf=True)


def test_schema_rejects_whitespace_quote_and_path_traversal() -> None:
    with pytest.raises(ValidationError):
        CitationAnchor.model_validate(
            {
                "source_id": "s1",
                "article_or_section": "1.1",
                "page_number": 1,
                "verbatim_quote": "      ",
                "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
            }
        )
    with pytest.raises(ValidationError):
        SourceDocument.model_validate(
            {
                "id": "s1",
                "pcode": "MOCK",
                "law_title": "Mock",
                "attachment_title": "Mock.pdf",
                "amended_date_roc": "115/01/01",
                "page_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
                "download_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
                "local_filename": "../escape.pdf",
                "sha256": "0" * 64,
                "page_count": 1,
                "fetched_at_utc": "2026-12-30T00:00:00Z",
            }
        )


def test_verifier_rejects_tampered_pdf_sha256(tmp_path: Path) -> None:
    rules = _copy_rules(tmp_path)
    raw = tmp_path / "raw"
    raw.mkdir()
    _write_minimal_pdf(raw / "mock.pdf", ["REAL CLAUSE ON PAGE ONE"])
    quote = "REAL CLAUSE ON PAGE ONE"
    anchor = {
        "source_id": "mock_pdf",
        "article_or_section": "Table",
        "page_number": 1,
        "verbatim_quote": quote,
        "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
    }
    ltc_path = rules / "ltc_central.json"
    ltc_data = json.loads(ltc_path.read_text(encoding="utf-8"))
    for tier in ltc_data["tiers"]:
        tier["citations"] = [anchor]
    ltc_data["assistive_options"] = [{**ltc_data["assistive_options"][0], "citations": [anchor]}]
    ltc_data["copay_rates"] = [{**ltc_data["copay_rates"][0], "citations": [anchor]}]
    ltc_data["transportation_zones"] = [{**z, "citations": [anchor]} for z in ltc_data["transportation_zones"]]
    ltc_path.write_text(json.dumps(ltc_data, ensure_ascii=False), encoding="utf-8")

    nhi_path = rules / "nhi_section9_oncology.json"
    nhi_data = json.loads(nhi_path.read_text(encoding="utf-8"))
    nhi_data["drugs"] = [{**nhi_data["drugs"][0], "citations": [anchor], "eligibility_branches": [{**nhi_data["drugs"][0]["eligibility_branches"][0], "citations": [anchor]}]}]
    nhi_path.write_text(json.dumps(nhi_data, ensure_ascii=False), encoding="utf-8")

    mi_path = rules / "nhi_major_illness.json"
    mi_data = json.loads(mi_path.read_text(encoding="utf-8"))
    mi_data["categories"] = [{**mi_data["categories"][0], "citations": [anchor]}]
    mi_path.write_text(json.dumps(mi_data, ensure_ascii=False), encoding="utf-8")

    # 故意寫入錯誤 SHA-256 驗證攔截
    manifest = [
        {
            "id": "mock_pdf",
            "pcode": "MOCK",
            "law_title": "Mock",
            "attachment_title": "Mock.pdf",
            "amended_date_roc": "115/01/01",
            "page_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
            "download_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
            "local_filename": "mock.pdf",
            "sha256": "a" * 64,
            "page_count": 1,
            "fetched_at_utc": "2026-12-30T00:00:00Z",
        }
    ]
    (raw / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    report = verify_rules(rules_dir=rules, raw_dir=raw, strict_pdf=True)
    assert not report.ok
    assert any("SHA-256 不符" in err for err in report.errors)


def test_verifier_passes_real_compiled_rulepack_schema_and_parity() -> None:
    compiled_path = REPO_ROOT / "web" / "src" / "generated" / "rulepack.json"
    if not compiled_path.exists():
        pytest.skip("rulepack.json 尚未編譯")
    pack = CompiledRulePack.model_validate(json.loads(compiled_path.read_text(encoding="utf-8")))
    loaded = load_rules(RULES_DIR)
    assert pack.verification.strict_pdf_verified is True
    assert pack.ltc.model_dump() == loaded.ltc.model_dump()
    assert pack.local_subsidies.model_dump() == loaded.local_subsidies.model_dump()
    assert pack.nhi_oncology.model_dump() == loaded.nhi_oncology.model_dump()
    assert pack.major_illness.model_dump() == loaded.major_illness.model_dump()
