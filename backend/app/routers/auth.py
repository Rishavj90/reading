from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from authlib.integrations.starlette_client import OAuth

from .. import config, db
from ..deps import current_user
from ..security import make_session

router = APIRouter(prefix="/auth", tags=["auth"])

oauth = OAuth()
if config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET:
    oauth.register(
        name="google",
        client_id=config.GOOGLE_CLIENT_ID,
        client_secret=config.GOOGLE_CLIENT_SECRET,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )


@router.get("/google")
async def google_login(request: Request):
    if not config.GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google OAuth is not configured (set GOOGLE_CLIENT_ID/SECRET in .env)")
    redirect_uri = str(request.url_for("auth_callback"))
    return await oauth.google.authorize_redirect(request, redirect_uri)


@router.get("/google/callback", name="auth_callback")
async def auth_callback(request: Request):
    token = await oauth.google.authorize_access_token(request)
    info = token.get("userinfo") or await oauth.google.userinfo(token=token)
    user_id = db.execute(
        "INSERT INTO users (google_sub, email, name, picture) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(google_sub) DO UPDATE SET email=excluded.email, name=excluded.name, "
        "picture=excluded.picture RETURNING id",
        (info["sub"], info.get("email"), info.get("name"), info.get("picture")),
    )
    user = db.query_one("SELECT id FROM users WHERE google_sub = ?", (info["sub"],))
    user_id = user["id"] if user else user_id
    response = RedirectResponse(config.FRONTEND_ORIGIN)
    response.set_cookie(
        config.SESSION_COOKIE, make_session(user_id),
        httponly=True, secure=config.FRONTEND_ORIGIN.startswith("https"),
        samesite="lax", max_age=60 * 60 * 24 * 30, path="/",
    )
    return response


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return {k: user.get(k) for k in ("id", "email", "name", "picture")}


@router.post("/logout")
def logout():
    response = RedirectResponse(config.FRONTEND_ORIGIN)
    response.delete_cookie(config.SESSION_COOKIE, path="/")
    return {"ok": True}
