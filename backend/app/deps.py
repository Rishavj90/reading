from fastapi import HTTPException, Request

from . import config, db
from .security import read_session


def current_user(request: Request) -> dict:
    user_id = read_session(request.cookies.get(config.SESSION_COOKIE))
    if user_id is None:
        raise HTTPException(401, "Not signed in")
    user = db.query_one("SELECT * FROM users WHERE id = ?", (user_id,))
    if user is None:
        raise HTTPException(401, "User not found")
    return user
