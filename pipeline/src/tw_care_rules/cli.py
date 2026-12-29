"""tw-care-rules 離線資料管線命令列工具。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tw_care_rules.compiler import compile_rulepack
from tw_care_rules.fetcher import (
    check_law_updates,
    fetch_all_official_pdfs,
    import_local_pdf,
    load_manifest,
)
from tw_care_rules.pdf_extractor import extract_pdf_pages_dual, search_pdf_pages
from tw_care_rules.verifier import resolve_safe_pdf_path, verify_rules


def _repo_root() -> Path:
    # pipeline/src/tw_care_rules/cli.py -> 上溯 3 層即 repo 根目錄
    return Path(__file__).resolve().parents[3]


def _cmd_fetch(args: argparse.Namespace) -> int:
    docs = fetch_all_official_pdfs(raw_dir=Path(args.raw_dir))
    for doc in docs:
        print(
            f"[OK] {doc.id} | {doc.law_title} / {doc.attachment_title} "
            f"| {doc.amended_date_roc} | {doc.page_count} 頁 | sha256={doc.sha256[:12]}..."
        )
    return 0


def _cmd_inspect_pdf(args: argparse.Namespace) -> int:
    raw_dir = Path(args.raw_dir)
    sources = {s.id: s for s in load_manifest(raw_dir)}
    source = sources.get(args.source)
    if source is None:
        print(f"找不到 source_id: {args.source}（可用：{list(sources.keys())}）", file=sys.stderr)
        return 1

    try:
        pdf_path = resolve_safe_pdf_path(raw_dir, source.local_filename)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    pages = extract_pdf_pages_dual(pdf_path)

    if args.query:
        hits = search_pdf_pages(pages, args.query, max_hits=args.max_hits)
        print(json.dumps({"source": args.source, "total_pages": len(pages), "hits": hits}, ensure_ascii=False, indent=2))
        return 0

    if args.page < 1 or args.page > len(pages):
        print(f"頁碼超出範圍：{args.page}（總頁數 {len(pages)}）", file=sys.stderr)
        return 1
    start = args.page
    end = min(len(pages), args.end_page if args.end_page else start)
    if end < start:
        print(f"end-page ({end}) 不可小於 page ({start})", file=sys.stderr)
        return 1
    for page_num in range(start, end + 1):
        variants = pages[page_num - 1]
        text = variants[0].strip() if variants else ""
        # 限制單次輸出長度，避免大型法規 PDF 爆掉終端機或上下文
        limit = args.max_chars
        truncated = text[:limit] + ("\n... [已截斷]" if len(text) > limit else "")
        print(f"=== {args.source} 第 {page_num}/{len(pages)} 頁 ===")
        print(truncated)
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    report = verify_rules(
        rules_dir=Path(args.rules_dir),
        raw_dir=Path(args.raw_dir),
        strict_pdf=args.strict_pdf,
    )
    if not report.ok:
        print(f"[FAIL] 驗證失敗（共 {len(report.errors)} 項錯誤）：", file=sys.stderr)
        for err in report.errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    pdf_status = "已完成 PDF 逐字比對" if report.strict_pdf_verified else "僅完成結構與 AST 檢查（無本地 PDF）"
    print(
        f"[OK] {pdf_status} | citations={report.total_citations} "
        f"| pdf_checked={report.pdf_checked_citations}"
    )
    return 0


def _cmd_import_local_pdf(args: argparse.Namespace) -> int:
    try:
        doc = import_local_pdf(
            Path(args.file),
            source_id=args.source_id,
            pcode=args.pcode,
            law_title=args.law_title,
            attachment_title=args.attachment_title,
            amended_date_roc=args.amended_date,
            page_url=args.page_url,
            raw_dir=Path(args.raw_dir),
            overwrite=args.overwrite,
        )
    except Exception as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    print(
        f"[OK] 已匯入 {doc.id} | {doc.local_filename} | {doc.page_count} 頁 | sha256={doc.sha256[:12]}..."
    )
    return 0


def _cmd_check_updates(args: argparse.Namespace) -> int:
    changes = check_law_updates(rulepack_path=Path(args.rulepack))
    if args.json:
        print(json.dumps({"has_updates": bool(changes), "changes": changes}, ensure_ascii=False, indent=2))
    elif changes:
        print(f"[UPDATE] 偵測到 {len(changes)} 項官方來源異動：")
        for ch in changes:
            print(
                f"  - {ch['source_id']} ({ch['pcode']}): "
                f"{ch['baseline_amended_date']} -> {ch['live_amended_date']} ({ch['reason']})"
            )
    else:
        print("[OK] 所有官方來源修正日期與附件連結皆與 rulepack.json 一致")
    return 2 if changes else 0


def _cmd_build_rulepack(args: argparse.Namespace) -> int:
    pack = compile_rulepack(
        rules_dir=Path(args.rules_dir),
        raw_dir=Path(args.raw_dir),
        output_path=Path(args.output),
        strict_pdf=not args.skip_pdf_check,
    )
    print(
        f"[OK] 已編譯 {args.output} | sources={len(pack.sources)} "
        f"| citations={pack.verification.total_citations} "
        f"| strict_pdf_verified={pack.verification.strict_pdf_verified}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    root = _repo_root()
    parser = argparse.ArgumentParser(prog="tw-care-rules", description="台灣長照與健保給付規定離線管線")
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser("fetch", help="從全國法規資料庫下載官方 PDF 與 manifest.json")
    p_fetch.add_argument("--raw-dir", default=str(root / "data" / "raw"))
    p_fetch.set_defaults(func=_cmd_fetch)

    p_inspect = sub.add_parser("inspect-pdf", help="檢視已下載 PDF 之指定頁碼或搜尋關鍵字")
    p_inspect.add_argument("--source", required=True, help="manifest.json 內的 source id")
    p_inspect.add_argument("--raw-dir", default=str(root / "data" / "raw"))
    p_inspect.add_argument("--page", type=int, default=1)
    p_inspect.add_argument("--end-page", type=int, default=None)
    p_inspect.add_argument("--query", default=None)
    p_inspect.add_argument("--max-hits", type=int, default=8)
    p_inspect.add_argument("--max-chars", type=int, default=3500)
    p_inspect.set_defaults(func=_cmd_inspect_pdf)

    p_verify = sub.add_parser("verify", help="驗證規則 Schema、AST 與 PDF 逐字引用錨點")
    p_verify.add_argument("--rules-dir", default=str(root / "rules"))
    p_verify.add_argument("--raw-dir", default=str(root / "data" / "raw"))
    p_verify.add_argument("--strict-pdf", action="store_true")
    p_verify.set_defaults(func=_cmd_verify)

    p_import = sub.add_parser("import-local-pdf", help="匯入人工下載之官方簡章 PDF 並更新 manifest.json")
    p_import.add_argument("--file", required=True)
    p_import.add_argument("--source-id", required=True)
    p_import.add_argument("--pcode", required=True)
    p_import.add_argument("--law-title", required=True)
    p_import.add_argument("--attachment-title", required=True)
    p_import.add_argument("--amended-date", required=True)
    p_import.add_argument("--page-url", required=True)
    p_import.add_argument("--raw-dir", default=str(root / "data" / "raw"))
    p_import.add_argument("--overwrite", action="store_true", help="允許覆寫既有本地匯入來源")
    p_import.set_defaults(func=_cmd_import_local_pdf)

    p_check = sub.add_parser("check-updates", help="檢查全國法規資料庫是否已有修法或附件更新")
    p_check.add_argument("--rulepack", default=str(root / "web" / "src" / "generated" / "rulepack.json"))
    p_check.add_argument("--json", action="store_true")
    p_check.set_defaults(func=_cmd_check_updates)

    p_build = sub.add_parser("build-rulepack", help="驗證並編譯 web/src/generated/rulepack.json")
    p_build.add_argument("--rules-dir", default=str(root / "rules"))
    p_build.add_argument("--raw-dir", default=str(root / "data" / "raw"))
    p_build.add_argument("--output", default=str(root / "web" / "src" / "generated" / "rulepack.json"))
    p_build.add_argument("--skip-pdf-check", action="store_true")
    p_build.set_defaults(func=_cmd_build_rulepack)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
