"""從全國法規資料庫（law.moj.gov.tw）動態抓取官方附件 PDF 與 SHA-256 清單。

不寫死會隨修法改變的 FileId，改從 LawAll.aspx 動態解析修正日期與附件名稱，
並將大檔存放在 gitignored 的 data/raw/，只把驗證後的結構化規則提交進版控。
"""

from __future__ import annotations

import hashlib
import html as html_lib
import io
import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import httpx
from pypdf import PdfReader

from tw_care_rules.schemas import SourceDocument

USER_AGENT = "tw-care-rules/0.1 (+https://github.com/sunpochin/tw-care-rules)"


@dataclass(frozen=True)
class TargetAttachment:
    """定義單一官方附件的識別碼與比對條件。"""

    source_id: str
    pcode: str
    filename_prefix: str
    label_keywords: tuple[str, ...]
    # 避免「附表四」誤中「附表四之一」，可指定必須排除的關鍵字
    exclude_keywords: tuple[str, ...] = ()


TARGET_ATTACHMENTS: tuple[TargetAttachment, ...] = (
    TargetAttachment(
        source_id="l0070059_table2",
        pcode="L0070059",
        filename_prefix="L0070059_table2",
        label_keywords=("附表二", "額度"),
    ),
    TargetAttachment(
        source_id="l0070059_table4",
        pcode="L0070059",
        filename_prefix="L0070059_table4",
        label_keywords=("附表四", "照顧組合表"),
        exclude_keywords=("四之一",),
    ),
    TargetAttachment(
        source_id="l0070059_table4_1",
        pcode="L0070059",
        filename_prefix="L0070059_table4_1",
        label_keywords=("附表四之一", "智慧科技輔具"),
    ),
    TargetAttachment(
        source_id="l0070059_table5",
        pcode="L0070059",
        filename_prefix="L0070059_table5",
        label_keywords=("附表五", "部分負擔"),
    ),
    TargetAttachment(
        source_id="l0060035_annex6",
        pcode="L0060035",
        filename_prefix="L0060035_annex6_drug_rules",
        label_keywords=("附件六", "藥品給付規定"),
    ),
    TargetAttachment(
        source_id="l0060015_table1",
        pcode="L0060015",
        filename_prefix="L0060015_table1_major_illness",
        label_keywords=("附表一", "重大傷病項目"),
    ),
)

_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)
_DATE_RE = re.compile(r"修正日期.*?</th[^>]*>\s*<td[^>]*>(.*?)</td>", re.S)
_FILE_LINK_RE = re.compile(r'<a[^>]*href="(LawGetFile\.ashx\?[^"]+)"[^>]*>(.*?)</a>', re.S)
_TAG_RE = re.compile(r"<[^>]+>")


def _strip_tags(raw: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(_TAG_RE.sub("", raw))).strip()


def parse_law_page(page_html: str) -> tuple[str, str, list[tuple[str, str]]]:
    """解析全國法規資料庫頁面，回傳 (法規名稱, 修正日期, [(相對連結, 附件文字)])。"""
    title_match = _TITLE_RE.search(page_html)
    title = _strip_tags(title_match.group(1)).replace("-全國法規資料庫", "") if title_match else "未知法規"
    date_match = _DATE_RE.search(page_html)
    amended_date = _strip_tags(date_match.group(1)) if date_match else "未知日期"
    links: list[tuple[str, str]] = []
    for href, label in _FILE_LINK_RE.findall(page_html):
        links.append((html_lib.unescape(href), _strip_tags(label)))
    return title, amended_date, links


def _match_attachment(
    links: list[tuple[str, str]],
    target: TargetAttachment,
) -> tuple[str, str]:
    for href, label in links:
        if target.exclude_keywords and any(ex in label for ex in target.exclude_keywords):
            continue
        if all(kw in label for kw in target.label_keywords):
            return href, label
    raise ValueError(f"找不到符合關鍵字的官方附件：{target.source_id} ({target.label_keywords})")


def fetch_all_official_pdfs(raw_dir: Path, timeout_seconds: float = 60.0) -> list[SourceDocument]:
    """下載所有目標官方 PDF，並將 SHA-256 與來源中繼資料寫入 manifest.json。"""
    raw_dir.mkdir(parents=True, exist_ok=True)
    by_pcode: dict[str, list[TargetAttachment]] = {}
    for item in TARGET_ATTACHMENTS:
        by_pcode.setdefault(item.pcode, []).append(item)

    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    documents: list[SourceDocument] = []

    with httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=timeout_seconds,
        follow_redirects=True,
    ) as client:
        for pcode, targets in by_pcode.items():
            page_url = f"https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode={pcode}"
            resp = client.get(page_url)
            resp.raise_for_status()
            law_title, amended_date, links = parse_law_page(resp.text)

            for target in targets:
                rel_href, label = _match_attachment(links, target)
                download_url = urljoin(page_url, rel_href)
                pdf_resp = client.get(download_url)
                pdf_resp.raise_for_status()
                payload = pdf_resp.content
                if not payload.startswith(b"%PDF"):
                    raise ValueError(f"下載內容非 PDF：{target.source_id} ({download_url})")

                local_filename = f"{target.filename_prefix}.pdf"
                local_path = raw_dir / local_filename
                local_path.write_bytes(payload)

                digest = hashlib.sha256(payload).hexdigest()
                page_count = len(PdfReader(str(local_path)).pages)

                documents.append(
                    SourceDocument(
                        id=target.source_id,
                        pcode=pcode,
                        law_title=law_title,
                        attachment_title=label,
                        amended_date_roc=amended_date,
                        page_url=page_url,
                        download_url=download_url,
                        local_filename=local_filename,
                        sha256=digest,
                        page_count=page_count,
                        fetched_at_utc=fetched_at,
                    )
                )

    manifest_path = raw_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps([doc.model_dump() for doc in documents], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return documents


def load_manifest(raw_dir: Path) -> list[SourceDocument]:
    """讀取已下載的 data/raw/manifest.json；若不存在則回傳明確錯誤。"""
    manifest_path = raw_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"找不到 {manifest_path}，請先執行 `uv run tw-care-rules fetch`。"
        )
    raw_items = json.loads(manifest_path.read_text(encoding="utf-8"))
    return [SourceDocument.model_validate(item) for item in raw_items]


_SAFE_SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def _atomic_write_bytes(target_path: Path, data: bytes) -> None:
    """以同目錄暫存檔搭配 os.replace 原子寫入，並拒絕覆寫符號連結。"""
    if target_path.is_symlink():
        raise ValueError(f"拒絕寫入符號連結：{target_path}")
    fd, tmp_name = tempfile.mkstemp(dir=target_path.parent, prefix=f".{target_path.name}.")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, target_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _ensure_contained_dest(raw_dir: Path, local_filename: str) -> Path:
    """確保寫入目標不是符號連結，且解析後嚴格位於 raw_dir 內。"""
    raw_root = raw_dir.resolve()
    dest = raw_root / local_filename
    if dest.is_symlink():
        raise ValueError(f"拒絕覆寫符號連結目標：{dest}")
    resolved = dest.resolve()
    if not resolved.is_relative_to(raw_root) or resolved == raw_root:
        raise ValueError(f"拒絕寫入 raw_dir 以外的檔案：{local_filename!r}")
    return resolved


def import_local_pdf(
    pdf_path: Path,
    *,
    source_id: str,
    pcode: str,
    law_title: str,
    attachment_title: str,
    amended_date_roc: str,
    page_url: str,
    raw_dir: Path,
    overwrite: bool = False,
) -> SourceDocument:
    """將人工取得的官方簡章 PDF（例如縣市加碼補助）匯入 raw_dir 並更新 manifest.json。"""
    if not pdf_path.is_file():
        raise FileNotFoundError(f"找不到有效本機 PDF 檔案：{pdf_path}")
    if not _SAFE_SOURCE_ID_RE.fullmatch(source_id):
        raise ValueError(
            f"source_id 僅允許小寫英數、底線與連字號（1–64 字元且須以英數開頭）：{source_id!r}"
        )

    # 禁止覆蓋內建官方來源 ID 或檔名（含大小寫不分比對，避免 macOS APFS 碰撞）
    official_ids = {t.source_id.casefold() for t in TARGET_ATTACHMENTS}
    official_filenames = {f"{t.filename_prefix}.pdf".casefold() for t in TARGET_ATTACHMENTS}
    local_filename = f"{source_id}.pdf"
    if source_id.casefold() in official_ids or local_filename.casefold() in official_filenames:
        raise ValueError(f"拒絕以 import-local-pdf 覆寫內建官方來源：{source_id!r}")

    payload = pdf_path.read_bytes()
    if not payload.startswith(b"%PDF"):
        raise ValueError(f"檔案內容非有效 PDF：{pdf_path}")

    # 先於記憶體完成 PDF 解析與 Schema 驗證，確認無誤後才落地寫檔
    digest = hashlib.sha256(payload).hexdigest()
    page_count = len(PdfReader(io.BytesIO(payload)).pages)
    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    doc = SourceDocument(
        id=source_id,
        pcode=pcode,
        law_title=law_title,
        attachment_title=attachment_title,
        amended_date_roc=amended_date_roc,
        page_url=page_url,
        download_url=page_url,
        local_filename=local_filename,
        sha256=digest,
        page_count=page_count,
        fetched_at_utc=fetched_at,
    )

    raw_dir.mkdir(parents=True, exist_ok=True)
    dest_path = _ensure_contained_dest(raw_dir, local_filename)
    manifest_path = _ensure_contained_dest(raw_dir, "manifest.json")
    existing: list[SourceDocument] = load_manifest(raw_dir) if manifest_path.exists() else []

    existing_same_file = [
        item
        for item in existing
        if item.local_filename.casefold() == local_filename.casefold() and item.id != source_id
    ]
    if existing_same_file:
        raise ValueError(f"檔名 `{local_filename}` 已被其他來源 `{existing_same_file[0].id}` 使用")

    already_exists = dest_path.exists() or any(item.id == source_id for item in existing)
    if already_exists and not overwrite:
        raise ValueError(f"來源 `{source_id}` 已存在；若要覆寫請明確加上 --overwrite")

    _atomic_write_bytes(dest_path, payload)

    # 只替換同 source_id 條目，保留其他官方來源紀錄不遺失
    updated = [item for item in existing if item.id != source_id] + [doc]
    manifest_bytes = (
        json.dumps([item.model_dump() for item in updated], ensure_ascii=False, indent=2) + "\n"
    ).encode("utf-8")
    _atomic_write_bytes(manifest_path, manifest_bytes)
    return doc


def check_law_updates(
    rulepack_path: Path,
    timeout_seconds: float = 30.0,
) -> list[dict[str, str]]:
    """比對 rulepack.json 基準與全國法規資料庫最新頁面，偵測修正日期或附件連結異動。"""
    if not rulepack_path.exists():
        raise FileNotFoundError(f"找不到 rulepack.json：{rulepack_path}")

    pack_data = json.loads(rulepack_path.read_text(encoding="utf-8"))
    baseline_sources: dict[str, SourceDocument] = {
        s.id: s for s in (SourceDocument.model_validate(item) for item in pack_data.get("sources", []))
    }

    by_pcode: dict[str, list[TargetAttachment]] = {}
    for item in TARGET_ATTACHMENTS:
        by_pcode.setdefault(item.pcode, []).append(item)

    changes: list[dict[str, str]] = []
    with httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=timeout_seconds,
        follow_redirects=True,
    ) as client:
        for pcode, targets in by_pcode.items():
            page_url = f"https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode={pcode}"
            resp = client.get(page_url)
            resp.raise_for_status()
            _, live_amended_date, links = parse_law_page(resp.text)

            for target in targets:
                rel_href, _ = _match_attachment(links, target)
                live_download_url = urljoin(page_url, rel_href)
                baseline = baseline_sources.get(target.source_id)
                if baseline is None:
                    changes.append(
                        {
                            "source_id": target.source_id,
                            "pcode": pcode,
                            "reason": "missing_in_baseline",
                            "baseline_amended_date": "",
                            "live_amended_date": live_amended_date,
                            "baseline_download_url": "",
                            "live_download_url": live_download_url,
                        }
                    )
                    continue
                if (
                    baseline.amended_date_roc != live_amended_date
                    or baseline.download_url != live_download_url
                ):
                    changes.append(
                        {
                            "source_id": target.source_id,
                            "pcode": pcode,
                            "reason": "law_or_attachment_changed",
                            "baseline_amended_date": baseline.amended_date_roc,
                            "live_amended_date": live_amended_date,
                            "baseline_download_url": baseline.download_url,
                            "live_download_url": live_download_url,
                        }
                    )
    return changes
