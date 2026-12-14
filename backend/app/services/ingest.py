"""Turn an uploaded PDF/TXT into page-tagged text chunks. No LLM involved."""
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from ..config import get_settings
from ..errors import AppError

CHUNK_TARGET = 1500   # characters per chunk (roughly 1–2k tokens of Chinese)
CHUNK_MAX = 2200
_SENTENCE_END = re.compile(r"(?<=[。！？!?；;])|(?<=\.\s)")


@dataclass
class Page:
    number: int
    text: str


@dataclass
class ChunkDraft:
    seq: int
    page_start: int
    page_end: int
    text: str


def normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("　", " ").replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf(path: Path) -> list[Page]:
    s = get_settings()
    try:
        # Open from bytes so the file is not kept locked (Windows cannot delete an open file).
        doc = pymupdf.open(stream=path.read_bytes(), filetype="pdf")
    except Exception as e:
        raise AppError("BAD_FILE", "無法開啟此 PDF，檔案可能已損毀或有密碼保護") from e
    with doc:
        if doc.needs_pass:
            raise AppError("BAD_FILE", "此 PDF 有密碼保護，請先移除密碼")
        if doc.page_count > s.max_pages:
            raise AppError("TOO_LARGE", f"PDF 共 {doc.page_count} 頁，目前上限為 {s.max_pages} 頁，請拆分後上傳")
        pages = [Page(i + 1, normalize(p.get_text("text", sort=True))) for i, p in enumerate(doc)]
    if not pages:
        raise AppError("EMPTY_FILE", "PDF 沒有任何頁面")
    empty = sum(1 for p in pages if len(p.text) < 20)
    if empty / len(pages) > 0.5:
        raise AppError("SCANNED_PDF", "這份 PDF 大多數頁面沒有文字層（可能是掃描檔），目前不支援 OCR，請改用文字版 PDF 或 TXT")
    return pages


def extract_txt(raw: bytes) -> list[Page]:
    for enc in ("utf-8-sig", "big5", "cp950", "gb18030"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise AppError("BAD_FILE", "無法辨識 TXT 的文字編碼，請另存為 UTF-8")
    text = normalize(text)
    if len(text) < 20:
        raise AppError("EMPTY_FILE", "TXT 內容太少，無法分析")
    return [Page(1, text)]  # TXT has no pages; everything is "page 1"


def _split_long(paragraph: str) -> list[str]:
    if len(paragraph) <= CHUNK_MAX:
        return [paragraph]
    parts, buf = [], ""
    for sentence in [s for s in _SENTENCE_END.split(paragraph) if s]:
        if len(sentence) > CHUNK_MAX:  # no punctuation at all: hard cut
            if buf:
                parts.append(buf)
                buf = ""
            while len(sentence) > CHUNK_MAX:
                parts.append(sentence[:CHUNK_TARGET])
                sentence = sentence[CHUNK_TARGET:]
        if len(buf) + len(sentence) > CHUNK_TARGET and buf:
            parts.append(buf)
            buf = ""
        buf += sentence
    if buf:
        parts.append(buf)
    return parts


def chunk_pages(pages: list[Page]) -> list[ChunkDraft]:
    """Pack paragraphs into ~CHUNK_TARGET-character chunks, remembering the page span."""
    chunks: list[ChunkDraft] = []
    buf: list[str] = []
    start = end = None
    size = 0

    def flush():
        nonlocal buf, start, size
        if buf:
            chunks.append(ChunkDraft(len(chunks), start, end, "\n".join(buf).strip()))
        buf, start, size = [], None, 0

    for page in pages:
        for para in [p.strip() for p in re.split(r"\n\s*\n|\n(?=\S)", page.text) if p.strip()]:
            for piece in _split_long(para):
                if size + len(piece) > CHUNK_TARGET and size > 0:
                    flush()
                if start is None:
                    start = page.number
                end = page.number
                buf.append(piece)
                size += len(piece) + 1
    flush()
    return [c for c in chunks if c.text]


def save_upload(filename: str, raw: bytes) -> tuple[str, Path]:
    s = get_settings()
    ext = Path(filename or "").suffix.lower()
    if ext not in (".pdf", ".txt"):
        raise AppError("BAD_FILE_TYPE", "只支援 PDF 與 TXT 檔案")
    if len(raw) > s.max_upload_mb * 1024 * 1024:
        raise AppError("TOO_LARGE", f"檔案超過 {s.max_upload_mb} MB 上限")
    if not raw:
        raise AppError("EMPTY_FILE", "檔案是空的")
    s.upload_dir.mkdir(parents=True, exist_ok=True)
    path = s.upload_dir / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(raw)
    return ext[1:], path


def parse_file(file_type: str, path: Path) -> tuple[list[Page], list[ChunkDraft]]:
    s = get_settings()
    pages = extract_pdf(path) if file_type == "pdf" else extract_txt(path.read_bytes())
    total = sum(len(p.text) for p in pages)
    if total > s.max_chars:
        raise AppError("TOO_LARGE", f"教材共約 {total:,} 字，目前上限為 {s.max_chars:,} 字，請拆分後上傳")
    return pages, chunk_pages(pages)
