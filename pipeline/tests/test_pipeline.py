"""tw-care-rules 離線驗證與編譯管線單元測試。"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from tw_care_rules.compiler import compile_rulepack
from tw_care_rules.fetcher import check_law_updates, import_local_pdf, load_manifest
from tw_care_rules.pdf_extractor import extract_pdf_pages_dual, normalize_for_match, search_pdf_pages
from tw_care_rules.schemas import CitationAnchor, CompiledRulePack, SourceDocument
from tw_care_rules.verifier import collect_all_citations, load_rules, verify_rules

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
            "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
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
    assert pack.verification.total_citations == len(collect_all_citations(loaded))
    assert pack.ltc.model_dump() == loaded.ltc.model_dump()
    assert pack.local_subsidies.model_dump() == loaded.local_subsidies.model_dump()
    assert pack.nhi_oncology.model_dump() == loaded.nhi_oncology.model_dump()
    assert pack.major_illness.model_dump() == loaded.major_illness.model_dump()


def test_dual_pdf_extractor_and_search(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pdf_path = tmp_path / "dual.pdf"
    _write_minimal_pdf(pdf_path, ["PRIMARY ENGINE TEXT"])
    pages = extract_pdf_pages_dual(pdf_path)
    assert len(pages) == 1
    assert any("PRIMARY ENGINE TEXT" in v for v in pages[0])

    # 模擬 pypdf 缺字但 pdfplumber 正常抽出文字的情境
    monkeypatch.setattr(
        "tw_care_rules.pdf_extractor.extract_pdf_pages",
        lambda _: [""],
    )
    dual_pages = extract_pdf_pages_dual(pdf_path)
    hits = search_pdf_pages(dual_pages, "PRIMARY ENGINE")
    assert len(hits) == 1
    assert hits[0]["page"] == 1


def test_verifier_rejects_boolean_in_operator_and_url_mismatch(tmp_path: Path) -> None:
    rules = _copy_rules(tmp_path)
    nhi_path = rules / "nhi_section9_oncology.json"
    nhi_data = json.loads(nhi_path.read_text(encoding="utf-8"))
    # midostaurin_9_76 的 newly_diagnosed_aml 為 boolean 題，不可使用 in 運算子
    midostaurin = next(d for d in nhi_data["drugs"] if d["id"] == "midostaurin_9_76")
    midostaurin["eligibility_branches"][0]["condition"]["items"].append(
        {"op": "in", "field": "newly_diagnosed_aml", "values": ["invalid"], "label_zh": "錯誤"}
    )
    nhi_path.write_text(json.dumps(nhi_data, ensure_ascii=False), encoding="utf-8")

    report = verify_rules(rules_dir=rules, strict_pdf=False)
    assert not report.ok
    assert any("僅支援 single_select" in err for err in report.errors)

    # 驗證 anchor.url 與 manifest page_url 不一致會遭拒絕
    rules2 = _copy_rules(tmp_path / "url_case")
    raw = tmp_path / "raw_url"
    raw.mkdir()
    _write_minimal_pdf(raw / "mock.pdf", ["REAL CLAUSE ON PAGE ONE"])
    sha = hashlib.sha256((raw / "mock.pdf").read_bytes()).hexdigest()
    bad_anchor = {
        "source_id": "mock_pdf",
        "article_or_section": "Table",
        "page_number": 1,
        "verbatim_quote": "REAL CLAUSE ON PAGE ONE",
        "url": "https://evil.example/phish",
    }
    ltc_path = rules2 / "ltc_central.json"
    ltc_data = json.loads(ltc_path.read_text(encoding="utf-8"))
    for tier in ltc_data["tiers"]:
        tier["citations"] = [bad_anchor]
    ltc_data["assistive_options"] = [{**ltc_data["assistive_options"][0], "citations": [bad_anchor]}]
    ltc_data["copay_rates"] = [{**ltc_data["copay_rates"][0], "citations": [bad_anchor]}]
    ltc_data["transportation_zones"] = [{**z, "citations": [bad_anchor]} for z in ltc_data["transportation_zones"]]
    ltc_path.write_text(json.dumps(ltc_data, ensure_ascii=False), encoding="utf-8")
    nhi2 = json.loads((rules2 / "nhi_section9_oncology.json").read_text(encoding="utf-8"))
    nhi2["drugs"] = [{**nhi2["drugs"][0], "citations": [bad_anchor], "eligibility_branches": [{**nhi2["drugs"][0]["eligibility_branches"][0], "citations": [bad_anchor]}]}]
    (rules2 / "nhi_section9_oncology.json").write_text(json.dumps(nhi2, ensure_ascii=False), encoding="utf-8")
    mi2 = json.loads((rules2 / "nhi_major_illness.json").read_text(encoding="utf-8"))
    mi2["categories"] = [{**mi2["categories"][0], "citations": [bad_anchor]}]
    (rules2 / "nhi_major_illness.json").write_text(json.dumps(mi2, ensure_ascii=False), encoding="utf-8")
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
            "sha256": sha,
            "page_count": 1,
            "fetched_at_utc": "2026-12-30T00:00:00Z",
        }
    ]
    (raw / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    url_report = verify_rules(rules_dir=rules2, raw_dir=raw, strict_pdf=True)
    assert not url_report.ok
    assert any("引用 URL 與 manifest 來源不一致" in err for err in url_report.errors)


def test_import_local_pdf_upserts_manifest_without_losing_entries(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    src1 = tmp_path / "first.pdf"
    src2 = tmp_path / "second.pdf"
    _write_minimal_pdf(src1, ["FIRST LOCAL SUBSIDY PDF"])
    _write_minimal_pdf(src2, ["SECOND LOCAL SUBSIDY PDF"])

    doc1 = import_local_pdf(
        src1,
        source_id="taipei_dental_115",
        pcode="LOCAL_TPE",
        law_title="台北市敬老假牙補助簡章",
        attachment_title="115年簡章.pdf",
        amended_date_roc="民國 115 年 01 月 01 日",
        page_url="https://example.gov.tw/taipei",
        raw_dir=raw,
    )
    doc2 = import_local_pdf(
        src2,
        source_id="ntpc_dental_115",
        pcode="LOCAL_NTPC",
        law_title="新北市老人假牙補助簡章",
        attachment_title="115年簡章.pdf",
        amended_date_roc="民國 115 年 02 月 01 日",
        page_url="https://example.gov.tw/ntpc",
        raw_dir=raw,
    )
    manifest = load_manifest(raw)
    assert [m.id for m in manifest] == [doc1.id, doc2.id]
    assert (raw / "taipei_dental_115.pdf").exists()
    assert (raw / "ntpc_dental_115.pdf").exists()

    # 預設拒絕覆寫既有本地來源；加上 overwrite=True 才更新
    with pytest.raises(ValueError, match="overwrite"):
        import_local_pdf(
            src2,
            source_id="taipei_dental_115",
            pcode="LOCAL_TPE",
            law_title="台北市敬老假牙補助簡章",
            attachment_title="115年修訂版.pdf",
            amended_date_roc="民國 115 年 03 月 01 日",
            page_url="https://example.gov.tw/taipei",
            raw_dir=raw,
        )
    updated = import_local_pdf(
        src2,
        source_id="taipei_dental_115",
        pcode="LOCAL_TPE",
        law_title="台北市敬老假牙補助簡章",
        attachment_title="115年修訂版.pdf",
        amended_date_roc="民國 115 年 03 月 01 日",
        page_url="https://example.gov.tw/taipei",
        raw_dir=raw,
        overwrite=True,
    )
    assert updated.sha256 == doc2.sha256
    assert len(load_manifest(raw)) == 2


def test_import_local_pdf_blocks_symlink_and_official_override(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    src = tmp_path / "sample.pdf"
    _write_minimal_pdf(src, ["VALID LOCAL PDF"])

    # 禁止覆寫內建官方來源（含大小寫不分碰撞）
    with pytest.raises(ValueError, match="內建官方來源"):
        import_local_pdf(
            src,
            source_id="l0070059_table2",
            pcode="L0070059",
            law_title="Fake",
            attachment_title="Fake.pdf",
            amended_date_roc="115/01/01",
            page_url="https://evil.example/fake",
            raw_dir=raw,
        )

    # 禁止不合法 source_id 字元
    with pytest.raises(ValueError, match="source_id"):
        import_local_pdf(
            src,
            source_id="../escape",
            pcode="LOCAL_X",
            law_title="Bad",
            attachment_title="Bad.pdf",
            amended_date_roc="115/01/01",
            page_url="https://example.gov.tw/bad",
            raw_dir=raw,
        )

    # 禁止覆寫符號連結目標
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"ORIGINAL_OUTSIDE")
    (raw / "symlink_doc.pdf").symlink_to(outside)
    with pytest.raises(ValueError, match="符號連結"):
        import_local_pdf(
            src,
            source_id="symlink_doc",
            pcode="LOCAL_SYM",
            law_title="Sym",
            attachment_title="Sym.pdf",
            amended_date_roc="115/01/01",
            page_url="https://example.gov.tw/sym",
            raw_dir=raw,
            overwrite=True,
        )
    assert outside.read_bytes() == b"ORIGINAL_OUTSIDE"


def test_check_law_updates_returns_empty_when_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pack_path = tmp_path / "rulepack.json"
    baseline = [
        {
            "id": "l0070059_table2",
            "pcode": "L0070059",
            "law_title": "長期照顧服務申請及給付辦法",
            "attachment_title": "附表二 額度.PDF",
            "amended_date_roc": "民國 114 年 06 月 19 日",
            "page_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
            "download_url": "https://law.moj.gov.tw/LawClass/LawGetFile.ashx?FileId=T2&lan=C",
            "local_filename": "L0070059_table2.pdf",
            "sha256": "0" * 64,
            "page_count": 1,
            "fetched_at_utc": "2026-12-29T00:00:00Z",
        },
        {
            "id": "l0070059_table4",
            "pcode": "L0070059",
            "law_title": "長期照顧服務申請及給付辦法",
            "attachment_title": "附表四 照顧組合表.PDF",
            "amended_date_roc": "民國 114 年 06 月 19 日",
            "page_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
            "download_url": "https://law.moj.gov.tw/LawClass/LawGetFile.ashx?FileId=T4&lan=C",
            "local_filename": "L0070059_table4.pdf",
            "sha256": "0" * 64,
            "page_count": 1,
            "fetched_at_utc": "2026-12-29T00:00:00Z",
        },
        {
            "id": "l0070059_table4_1",
            "pcode": "L0070059",
            "law_title": "長期照顧服務申請及給付辦法",
            "attachment_title": "附表四之一 智慧科技輔具.PDF",
            "amended_date_roc": "民國 114 年 06 月 19 日",
            "page_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
            "download_url": "https://law.moj.gov.tw/LawClass/LawGetFile.ashx?FileId=T41&lan=C",
            "local_filename": "L0070059_table4_1.pdf",
            "sha256": "0" * 64,
            "page_count": 1,
            "fetched_at_utc": "2026-12-29T00:00:00Z",
        },
        {
            "id": "l0070059_table5",
            "pcode": "L0070059",
            "law_title": "長期照顧服務申請及給付辦法",
            "attachment_title": "附表五 部分負擔.PDF",
            "amended_date_roc": "民國 114 年 06 月 19 日",
            "page_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
            "download_url": "https://law.moj.gov.tw/LawClass/LawGetFile.ashx?FileId=T5&lan=C",
            "local_filename": "L0070059_table5.pdf",
            "sha256": "0" * 64,
            "page_count": 1,
            "fetched_at_utc": "2026-12-29T00:00:00Z",
        },
        {
            "id": "l0060035_annex6",
            "pcode": "L0060035",
            "law_title": "全民健康保險藥物給付項目及支付標準",
            "attachment_title": "附件六 藥品給付規定.PDF",
            "amended_date_roc": "民國 115 年 08 月 24 日",
            "page_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0060035",
            "download_url": "https://law.moj.gov.tw/LawClass/LawGetFile.ashx?FileId=A6&lan=C",
            "local_filename": "L0060035_annex6_drug_rules.pdf",
            "sha256": "0" * 64,
            "page_count": 1,
            "fetched_at_utc": "2026-12-29T00:00:00Z",
        },
        {
            "id": "l0060015_table1",
            "pcode": "L0060015",
            "law_title": "全民健康保險保險對象免自行負擔費用辦法",
            "attachment_title": "附表一 重大傷病項目.PDF",
            "amended_date_roc": "民國 113 年 09 月 16 日",
            "page_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0060015",
            "download_url": "https://law.moj.gov.tw/LawClass/LawGetFile.ashx?FileId=M1&lan=C",
            "local_filename": "L0060015_table1_major_illness.pdf",
            "sha256": "0" * 64,
            "page_count": 1,
            "fetched_at_utc": "2026-12-29T00:00:00Z",
        },
    ]
    pack_path.write_text(json.dumps({"sources": baseline}), encoding="utf-8")

    class FakeResp:
        def __init__(self, text: str) -> None:
            self.text = text

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        def __init__(self, **_: object) -> None:
            pass

        def __enter__(self) -> FakeClient:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def get(self, url: str) -> FakeResp:
            if "L0070059" in url:
                return FakeResp(
                    "<th>修正日期</th><td>民國 114 年 06 月 19 日</td>"
                    '<a href="LawGetFile.ashx?FileId=T2&amp;lan=C">附表二 額度.PDF</a>'
                    '<a href="LawGetFile.ashx?FileId=T4&amp;lan=C">附表四 照顧組合表.PDF</a>'
                    '<a href="LawGetFile.ashx?FileId=T41&amp;lan=C">附表四之一 智慧科技輔具.PDF</a>'
                    '<a href="LawGetFile.ashx?FileId=T5&amp;lan=C">附表五 部分負擔.PDF</a>'
                )
            if "L0060035" in url:
                return FakeResp(
                    "<th>修正日期</th><td>民國 115 年 08 月 24 日</td>"
                    '<a href="LawGetFile.ashx?FileId=A6&amp;lan=C">附件六 藥品給付規定.PDF</a>'
                )
            return FakeResp(
                "<th>修正日期</th><td>民國 113 年 09 月 16 日</td>"
                '<a href="LawGetFile.ashx?FileId=M1&amp;lan=C">附表一 重大傷病項目.PDF</a>'
            )

    monkeypatch.setattr("tw_care_rules.fetcher.httpx.Client", FakeClient)
    assert check_law_updates(rulepack_path=pack_path) == []


def test_check_law_updates_detects_amendment_and_url_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pack_path = tmp_path / "rulepack.json"
    baseline = [
        {
            "id": "l0070059_table2",
            "pcode": "L0070059",
            "law_title": "長期照顧服務申請及給付辦法",
            "attachment_title": "附表二 長照需要等級及長照服務給付項目之額度.PDF",
            "amended_date_roc": "民國 114 年 06 月 19 日",
            "page_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0070059",
            "download_url": "https://law.moj.gov.tw/LawClass/LawGetFile.ashx?FileId=OLD1&lan=C",
            "local_filename": "L0070059_table2.pdf",
            "sha256": "0" * 64,
            "page_count": 1,
            "fetched_at_utc": "2026-12-29T00:00:00Z",
        }
    ]
    pack_path.write_text(json.dumps({"sources": baseline}), encoding="utf-8")

    class FakeResp:
        def __init__(self, text: str) -> None:
            self.text = text

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        def __init__(self, **_: object) -> None:
            pass

        def __enter__(self) -> FakeClient:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def get(self, url: str) -> FakeResp:
            if "L0070059" in url:
                return FakeResp(
                    "<title>長期照顧服務申請及給付辦法-全國法規資料庫</title>"
                    "<th>修正日期</th><td>民國 115 年 07 月 01 日</td>"
                    '<a href="LawGetFile.ashx?FileId=NEW2&amp;lan=C">附表二 額度.PDF</a>'
                    '<a href="LawGetFile.ashx?FileId=T4&amp;lan=C">附表四 照顧組合表.PDF</a>'
                    '<a href="LawGetFile.ashx?FileId=T41&amp;lan=C">附表四之一 智慧科技輔具.PDF</a>'
                    '<a href="LawGetFile.ashx?FileId=T5&amp;lan=C">附表五 部分負擔.PDF</a>'
                )
            if "L0060035" in url:
                return FakeResp(
                    "<title>全民健康保險藥物給付項目及支付標準</title>"
                    "<th>修正日期</th><td>民國 115 年 08 月 24 日</td>"
                    '<a href="LawGetFile.ashx?FileId=A6&amp;lan=C">附件六 藥品給付規定.PDF</a>'
                )
            return FakeResp(
                "<title>全民健康保險保險對象免自行負擔費用辦法</title>"
                "<th>修正日期</th><td>民國 113 年 09 月 16 日</td>"
                '<a href="LawGetFile.ashx?FileId=M1&amp;lan=C">附表一 重大傷病項目.PDF</a>'
            )

    monkeypatch.setattr("tw_care_rules.fetcher.httpx.Client", FakeClient)
    changes = check_law_updates(rulepack_path=pack_path)
    t2 = next(c for c in changes if c["source_id"] == "l0070059_table2")
    assert t2["reason"] == "law_or_attachment_changed"
    assert t2["live_amended_date"] == "民國 115 年 07 月 01 日"
    assert "FileId=NEW2" in t2["live_download_url"]
