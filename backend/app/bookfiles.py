"""Local file storage + EPUB/PDF metadata, cover and text extraction."""
import html
import re
import uuid
from pathlib import Path

from . import config


def save_upload(user_id: int, filename: str, data: bytes) -> Path:
    suffix = Path(filename).suffix.lower()
    folder = config.UPLOAD_DIR / str(user_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{suffix}"
    path.write_bytes(data)
    return path


def _strip_tags(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse_pdf(path: Path) -> dict:
    import pymupdf as fitz

    doc = fitz.open(path)
    meta = doc.metadata or {}
    cover = None
    unit_count = len(doc)
    if unit_count:
        pix = doc[0].get_pixmap(matrix=fitz.Matrix(0.6, 0.6))
        cover_path = config.COVER_DIR / f"{path.stem}.png"
        cover_path.parent.mkdir(parents=True, exist_ok=True)
        pix.save(str(cover_path))
        cover = str(cover_path)
    doc.close()
    return {
        "title": (meta.get("title") or "").strip() or path.stem,
        "author": (meta.get("author") or "").strip() or None,
        "isbn": None,
        "unit_count": unit_count,
        "cover_path": cover,
    }


def parse_epub(path: Path) -> dict:
    import ebooklib
    from ebooklib import epub

    book = epub.read_epub(str(path))
    def first(tag):
        vals = book.get_metadata(tag)
        return vals[0][0].strip() if vals else None

    isbn = None
    for ident, _ in book.get_metadata("DC", "identifier"):
        digits = re.sub(r"[^0-9Xx]", "", ident or "")
        if len(digits) >= 10:
            isbn = digits
            break
    cover = None
    for item in book.get_items():
        props = getattr(item, "properties", []) or []
        if item.get_type() == ebooklib.ITEM_COVER or "cover-image" in props:
            name = getattr(item, "file_name", "cover")
            ext = Path(name).suffix or ".png"
            cover_path = config.COVER_DIR / f"{path.stem}{ext}"
            cover_path.parent.mkdir(parents=True, exist_ok=True)
            cover_path.write_bytes(item.get_content())
            cover = str(cover_path)
            break
    unit_count = len(book.get_items_of_type(ebooklib.ITEM_DOCUMENT)) or len(book.spine) or None
    return {
        "title": first("DC", "title") or path.stem,
        "author": first("DC", "creator"),
        "isbn": isbn,
        "unit_count": unit_count,
        "cover_path": cover,
    }


def extract_text(path: Path, fmt: str, limit: int = 120_000) -> str:
    try:
        if fmt == "pdf":
            import pymupdf as fitz
            doc = fitz.open(path)
            text = "\n".join(page.get_text() for page in doc)
            doc.close()
            return text[:limit]
        from ebooklib import epub
        book = epub.read_epub(str(path))
        parts = []
        for item in book.get_items():
            if item.get_type() == 9:  # DOCUMENT
                parts.append(_strip_tags(item.get_content().decode("utf-8", "ignore")))
        return "\n".join(parts)[:limit]
    except Exception:
        return ""


def excerpt_around(text: str, needle: str, window: int = 2500) -> str:
    if needle and needle.strip():
        idx = text.lower().find(needle.strip().lower()[:120])
        if idx >= 0:
            start = max(0, idx - window)
            return text[start: idx + len(needle) + window]
    return text[: window * 2]
