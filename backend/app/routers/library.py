from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException

from .. import db
from ..deps import current_user
from ..routers.books import _owned
from ..schemas import NoteIn, ReviewIn, SessionIn

router = APIRouter(tags=["library"])


# ---------- sessions + dashboard ----------

@router.post("/books/{user_book_id}/sessions")
def log_session(user_book_id: int, body: SessionIn, user: dict = Depends(current_user)):
    _owned(user["id"], user_book_id)
    minutes = body.minutes
    if minutes == 0 and body.started_at and body.ended_at:
        try:
            start = datetime.fromisoformat(body.started_at.replace("Z", "+00:00"))
            end = datetime.fromisoformat(body.ended_at.replace("Z", "+00:00"))
            minutes = max(0.0, (end - start).total_seconds() / 60)
        except ValueError:
            pass
    sid = db.execute(
        "INSERT INTO sessions (user_id, user_book_id, started_at, ended_at, minutes, pages, "
        "location_start, location_end) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (user["id"], user_book_id, body.started_at, body.ended_at, round(minutes, 2),
         body.pages, body.location_start, body.location_end))
    return db.query_one("SELECT * FROM sessions WHERE id = ?", (sid,))


@router.get("/stats/dashboard")
def dashboard(user: dict = Depends(current_user)):
    uid = user["id"]
    today = date.today().isoformat()
    week_ago = (date.today() - timedelta(days=7)).isoformat()
    pages_today = db.query_one(
        "SELECT COALESCE(SUM(pages),0) AS n FROM sessions WHERE user_id=? AND date(created_at)=?",
        (uid, today))["n"]
    minutes_today = db.query_one(
        "SELECT COALESCE(SUM(minutes),0) AS n FROM sessions WHERE user_id=? AND date(created_at)=?",
        (uid, today))["n"]
    minutes_week = db.query_one(
        "SELECT COALESCE(SUM(minutes),0) AS n FROM sessions WHERE user_id=? AND date(created_at)>=?",
        (uid, week_ago))["n"]
    finished_year = db.query_one(
        "SELECT COUNT(*) AS n FROM user_books WHERE user_id=? AND status='finished' AND "
        "substr(last_read_at,1,4)=?", (uid, today[:4]))["n"]
    days = [r["d"] for r in db.query(
        "SELECT DISTINCT date(created_at) AS d FROM sessions WHERE user_id=? ORDER BY d DESC", (uid,))]
    streak = 0
    expected = date.today()
    dayset = set(days)
    while expected.isoformat() in dayset:
        streak += 1
        expected -= timedelta(days=1)
    currently = db.query(
        "SELECT ub.id, ub.progress_percent, ub.last_read_at, b.title, b.author "
        "FROM user_books ub JOIN canonical_books b ON b.id=ub.book_id "
        "WHERE ub.user_id=? AND ub.status='reading' ORDER BY ub.last_read_at DESC LIMIT 5", (uid,))
    return {
        "pages_read_today": pages_today,
        "minutes_today": round(minutes_today, 1),
        "minutes_last_7_days": round(minutes_week, 1),
        "streak_days": streak,
        "books_finished_this_year": finished_year,
        "currently_reading": currently,
    }


# ---------- notes (private) ----------

@router.post("/books/{user_book_id}/notes")
def create_note(user_book_id: int, body: NoteIn, user: dict = Depends(current_user)):
    _owned(user["id"], user_book_id)
    nid = db.execute(
        "INSERT INTO notes (user_id, user_book_id, location, page, quote, body) VALUES (?,?,?,?,?,?)",
        (user["id"], user_book_id, body.location, body.page, body.quote, body.body))
    return db.query_one("SELECT * FROM notes WHERE id=?", (nid,))


@router.get("/books/{user_book_id}/notes")
def list_notes(user_book_id: int, user: dict = Depends(current_user)):
    _owned(user["id"], user_book_id)
    return db.query(
        "SELECT * FROM notes WHERE user_book_id=? AND user_id=? ORDER BY created_at DESC",
        (user_book_id, user["id"]))


@router.patch("/notes/{note_id}")
def update_note(note_id: int, body: NoteIn, user: dict = Depends(current_user)):
    db.execute(
        "UPDATE notes SET location=?, page=?, quote=?, body=?, updated_at=CURRENT_TIMESTAMP "
        "WHERE id=? AND user_id=?",
        (body.location, body.page, body.quote, body.body, note_id, user["id"]))
    row = db.query_one("SELECT * FROM notes WHERE id=? AND user_id=?", (note_id, user["id"]))
    if row is None:
        raise HTTPException(404, "Note not found")
    return row


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, user: dict = Depends(current_user)):
    db.execute("DELETE FROM notes WHERE id=? AND user_id=?", (note_id, user["id"]))
    return {"ok": True}


# ---------- reviews (public, per canonical book) ----------

@router.post("/books/{user_book_id}/reviews")
def upsert_review(user_book_id: int, body: ReviewIn, user: dict = Depends(current_user)):
    book = _owned(user["id"], user_book_id)
    db.execute(
        "INSERT INTO reviews (user_id, book_id, rating, body, spoiler) VALUES (?,?,?,?,?) "
        "ON CONFLICT(user_id, book_id) DO UPDATE SET rating=excluded.rating, "
        "body=excluded.body, spoiler=excluded.spoiler, updated_at=CURRENT_TIMESTAMP",
        (user["id"], book["book_id"], body.rating, body.body, int(body.spoiler)))
    return db.query_one(
        "SELECT r.*, u.name AS reviewer_name FROM reviews r JOIN users u ON u.id=r.user_id "
        "WHERE r.user_id=? AND r.book_id=?", (user["id"], book["book_id"]))


@router.get("/canonical-books/{book_id}/reviews")
def list_reviews(book_id: int, user: dict = Depends(current_user)):
    return db.query(
        "SELECT r.*, u.name AS reviewer_name FROM reviews r JOIN users u ON u.id=r.user_id "
        "WHERE r.book_id=? ORDER BY r.created_at DESC", (book_id,))


@router.delete("/reviews/{review_id}")
def delete_review(review_id: int, user: dict = Depends(current_user)):
    db.execute("DELETE FROM reviews WHERE id=? AND user_id=?", (review_id, user["id"]))
    return {"ok": True}
