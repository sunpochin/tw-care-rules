"""PDF 文字抽取與中日韓排版空白正規化工具。

政府法規 PDF（尤其雙欄表格與中文斷行）經 pypdf 抽出後常夾雜多餘空白或換行，
部分附件六頁面亦會遇到 CMap 異常；因此採用 pypdf + pdfplumber 雙引擎逐頁抽取，
驗證逐字引句時仍嚴格要求完整子字串命中指定頁碼，絕不使用模糊比對。
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pdfplumber
from pypdf import PdfReader

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_for_match(text: str) -> str:
    """NFKC 正規化並移除所有空白字元，保留標點與數值以維持嚴格逐字比對。"""
    normalized = unicodedata.normalize("NFKC", text)
    return _WHITESPACE_RE.sub("", normalized)


def extract_pdf_pages(pdf_path: Path) -> list[str]:
    """回傳 0-indexed 的每頁純文字清單（對應 1-indexed 頁碼為 index + 1）。"""
    reader = PdfReader(str(pdf_path))
    pages: list[str] = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
    return pages


def extract_pdf_pages_dual(pdf_path: Path) -> list[tuple[str, ...]]:
    """結合 pypdf 與 pdfplumber 雙引擎逐頁抽取文字；同頁完全相同時自動去重。"""
    pypdf_pages = extract_pdf_pages(pdf_path)
    plumber_pages: list[str] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            plumber_pages.append(page.extract_text() or "")

    if len(pypdf_pages) != len(plumber_pages):
        raise ValueError(
            f"雙引擎 PDF 頁數不一致：{pdf_path.name} (pypdf={len(pypdf_pages)}, pdfplumber={len(plumber_pages)})"
        )
    combined: list[tuple[str, ...]] = []
    for pypdf_text, plumber_text in zip(pypdf_pages, plumber_pages, strict=True):
        candidates = (pypdf_text,) if pypdf_text == plumber_text else (pypdf_text, plumber_text)
        combined.append(candidates)
    return combined


def search_pdf_pages(
    pages: list[str] | list[tuple[str, ...]],
    keyword: str,
    max_hits: int = 8,
) -> list[dict[str, object]]:
    """在 PDF 頁面清單搜尋關鍵字（支援雙引擎文字、忽略大小寫與空白斷行），僅回傳有限片段。"""
    needle = normalize_for_match(keyword).lower()
    hits: list[dict[str, object]] = []
    for idx, entry in enumerate(pages, start=1):
        variants = (entry,) if isinstance(entry, str) else entry
        for raw_text in variants:
            compact = normalize_for_match(raw_text)
            pos = compact.lower().find(needle)
            if pos == -1:
                continue
            start = max(0, pos - 120)
            end = min(len(compact), pos + len(needle) + 260)
            hits.append(
                {
                    "page": idx,
                    "snippet": compact[start:end],
                }
            )
            break
        if len(hits) >= max_hits:
            break
    return hits
