from pydantic import BaseModel, Field


class ProgressIn(BaseModel):
    location: str | None = None
    percent: float = Field(ge=0, le=100)
    status: str | None = None


class SessionIn(BaseModel):
    started_at: str | None = None
    ended_at: str | None = None
    minutes: float = Field(default=0, ge=0)
    pages: int = Field(default=0, ge=0)
    location_start: str | None = None
    location_end: str | None = None


class NoteIn(BaseModel):
    location: str | None = None
    page: int | None = None
    quote: str | None = None
    body: str


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    body: str
    spoiler: bool = False


class AiIn(BaseModel):
    user_book_id: int
    selected_text: str = ""
    action: str = "explain"  # explain | summarize | define | chat
    question: str | None = None
    page: int | None = None
