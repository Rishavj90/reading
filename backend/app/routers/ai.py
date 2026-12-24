from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from .. import bookfiles, config, db
from ..deps import current_user
from ..routers.books import _owned
from ..schemas import AiIn

router = APIRouter(prefix="/ai", tags=["ai"])

INSTRUCTIONS = {
    "explain": "Explain the selected passage simply and clearly. Assume the reader is smart but may not know the context or jargon.",
    "define": "Define/explain any difficult words or concepts in the selected passage, briefly, one by one.",
    "summarize": "Summarise the surrounding passage in a few sentences.",
    "chat": "Answer the reader's question about this book, using the excerpt as context.",
}


@router.post("/explain")
def explain(body: AiIn, user: dict = Depends(current_user)):
    if not config.SARVAM_API_KEY:
        raise HTTPException(503, "Sarvam API key is not configured on the server")
    book = _owned(user["id"], body.user_book_id)

    recent = db.query_one(
        "SELECT COUNT(*) AS n FROM ai_usage WHERE user_id=? AND created_at >= datetime('now','-1 hour')",
        (user["id"],))["n"]
    if recent >= config.AI_HOURLY_LIMIT:
        raise HTTPException(429, "AI hourly limit reached, try again later")

    text = bookfiles.extract_text(Path(book["file_path"]), book["format"])
    excerpt = bookfiles.excerpt_around(text, body.selected_text)
    instruction = INSTRUCTIONS.get(body.action, INSTRUCTIONS["explain"])
    question_line = f"\nReader's question: {body.question}" if body.question else ""
    prompt = (
        f"{instruction}{question_line}\n\n"
        f"Book: {book['title']} by {book.get('author') or 'unknown author'}\n"
        f"Selected text: {body.selected_text}\n\nExcerpt:\n{excerpt[:6000]}"
    )

    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=config.SARVAM_API_KEY)
    try:
        response = client.chat.completions_v2(
            model=config.SARVAM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1200,
        )
    except Exception as exc:
        raise HTTPException(502, f"Sarvam request failed: {exc}")
    db.execute("INSERT INTO ai_usage (user_id, kind) VALUES (?, ?)", (user["id"], body.action))
    return {"answer": response.choices[0].message.content, "model": config.SARVAM_MODEL}
