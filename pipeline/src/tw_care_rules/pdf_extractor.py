"""PDF 文字抽取與中日韓排版空白正規化工具。

政府法規 PDF（尤其雙欄表格與中文斷行）經 pypdf 抽出後常夾雜多餘空白或換行；
驗證逐字引句時先移除空白字元與統一全形／半形括號間空白，但保留原引句供人類閱讀，
避免使用模糊比對而放過竄改數字或虛構條文。
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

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


def search_pdf_pages(pages: list[str], keyword: str, max_hits: int = 8) -> list[dict[str, object]]:
    """在 PDF 頁面清單搜尋關鍵字（忽略大小寫與空白斷行），僅回傳有限命中片段避免傾倒全文。"""
    needle = normalize_for_match(keyword).lower()
    hits: list[dict[str, object]] = []
    for idx, raw_text in enumerate(pages, start=1):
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
        if len(hits) >= max_hits:
            break
    return hits
