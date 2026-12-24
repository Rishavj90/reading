import hashlib
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from .. import bookfiles, config, db
from ..deps import current_user
from ..schemas import ProgressIn

router = APIRouter(prefix="/books", tags=["books"])

MEDIA = {"epub": "application/epub+zip", "pdf": "application/pdf"}


def _owned(user_id: int, user_book_id: int) -> dict:
    row = db.query_one(
        "SELECT ub.*, b.title, b.author, b.isbn, b.cover_path, b.id AS book_id "
        "FROM user_books ub JOIN canonical_books b ON b.id = ub.book_id "
        "WHERE ub.id = ? AND ub.user_id = ?", (user_book_id, user_id))
    if row is None:
        raise HTTPException(404, "Book not found in your shelf")
    return row


@router.post("/upload")
async def upload(file: UploadFile = File(...), user: dict = Depends(current_user)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".epub", ".pdf"):
        raise HTTPException(415, "Only .epub and .pdf files are supported")
    data = await file.read()
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, "File too large")
    fmt = suffix[1:]
    file_hash = hashlib.sha256(data).hexdigest()

    existing = db.query_one(
        "SELECT * FROM user_books WHERE user_id = ? AND file_hash = ?", (user["id"], file_hash))
    if existing:
        return {**existing, "duplicate": True}

    saved = bookfiles.save_upload(user["id"], file.filename, data)
    try:
        meta = bookfiles.parse_pdf(saved) if fmt == "pdf" else bookfiles.parse_epub(saved)
    except Exception as exc:
        saved.unlink(missing_ok=True)
        raise HTTPException(422, f"Could not read this file: {exc}")

    canonical = None
    if meta.get("isbn"):
        canonical = db.query_one("SELECT * FROM canonical_books WHERE isbn = ?", (meta["isbn"],))
    if canonical is None:
        canonical = db.query_one(
            "SELECT * FROM canonical_books WHERE lower(title) = lower(?) AND lower(author) = lower(?)",
            (meta["title"], meta.get("author") or ""))
    if canonical is None:
        book_id = db.execute(
            "INSERT INTO canonical_books (title, author, isbn, cover_path) VALUES (?, ?, ?, ?)",
            (meta["title"], meta.get("author"), meta.get("isbn"), meta["cover_path"]))
    else:
        book_id = canonical["id"]
        if not canonical.get("cover_path") and meta.get("cover_path"):
            db.execute("UPDATE canonical_books SET cover_path = ? WHERE id = ?",
                       (meta["cover_path"], book_id))

    user_book_id = db.execute(
        "INSERT INTO user_books (user_id, book_id, format, file_path, file_name, file_size, "
        "file_hash, unit_count) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (user["id"], book_id, fmt, str(saved), file.filename, len(data), file_hash, meta["unit_count"]))
    return _owned(user["id"], user_book_id)


@router.get("")
def shelf(status: str | None = Query(None), q: str | None = Query(None),
          user: dict = Depends(current_user)):
    sql = ("SELECT ub.id, ub.format, ub.file_name, ub.unit_count, ub.progress_location, "
           "ub.progress_percent, ub.status, ub.added_at, ub.last_read_at, "
           "b.id AS book_id, b.title, b.author, b.isbn, b.cover_path "
           "FROM user_books ub JOIN canonical_books b ON b.id = ub.book_id WHERE ub.user_id = ?")
    params: list = [user["id"]]
    if status:
        sql += " AND ub.status = ?"
        params.append(status)
    if q:
        sql += " AND (b.title LIKE ? OR b.author LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    sql += " ORDER BY COALESCE(ub.last_read_at, ub.added_at) DESC"
    return db.query(sql, tuple(params))


@router.get("/{user_book_id}")
def detail(user_book_id: int, user: dict = Depends(current_user)):
    book = _owned(user["id"], user_book_id)
    book["notes_count"] = db.query_one(
        "SELECT COUNT(*) AS n FROM notes WHERE user_book_id = ?", (user_book_id,))["n"]
    agg = db.query_one(
        "SELECT COUNT(*) AS n, AVG(rating) AS avg FROM reviews WHERE book_id = ?", (book["book_id"],))
    book["review_count"] = agg["n"]
    book["avg_rating"] = agg["avg"]
    return book


@router.get("/{user_book_id}/file")
def book_file(user_book_id: int, user: dict = Depends(current_user)):
    book = _owned(user["id"], user_book_id)
    path = Path(book["file_path"])
    if not path.exists():
        raise HTTPException(404, "File missing on server")
    return FileResponse(path, media_type=MEDIA.get(book["format"], "application/octet-stream"),
                        filename=book["file_name"])


@router.get("/{user_book_id}/cover")
def book_cover(user_book_id: int, user: dict = Depends(current_user)):
    book = _owned(user["id"], user_book_id)
    if not book.get("cover_path") or not Path(book["cover_path"]).exists():
        raise HTTPException(404, "No cover available")
    return FileResponse(book["cover_path"])


@router.patch("/{user_book_id}/progress")
def progress(user_book_id: int, body: ProgressIn, user: dict = Depends(current_user)):
    book = _owned(user["id"], user_book_id)
    status = body.status or book["status"]
    if status not in ("want_to_read", "reading", "finished", "abandoned"):
        raise HTTPException(422, "Invalid status")
    if body.percent >= 99 and not body.status:
        status = "finished"
    elif body.percent > 0 and status == "want_to_read":
        status = "reading"
    db.execute(
        "UPDATE user_books SET progress_location = ?, progress_percent = ?, status = ?, "
        "last_read_at = CURRENT_TIMESTAMP WHERE id = ?",
        (body.location if body.location is not None else book["progress_location"],
         body.percent, status, user_book_id))
    return _owned(user["id"], user_book_id)


@router.delete("/{user_book_id}")
def remove(user_book_id: int, user: dict = Depends(current_user)):
    book = _owned(user["id"], user_book_id)
    db.execute("DELETE FROM user_books WHERE id = ?", (user_book_id,))
    Path(book["file_path"]).unlink(missing_ok=True)
    return {"ok": True}
