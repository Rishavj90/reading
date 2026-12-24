import base64
import hashlib
import hmac
import json
import time

from . import config


def _sign(payload: bytes) -> str:
    digest = hmac.new(config.SESSION_SECRET.encode(), payload, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def make_session(user_id: int) -> str:
    body = json.dumps({"uid": user_id, "exp": int(time.time()) + 60 * 60 * 24 * 30}).encode()
    encoded = base64.urlsafe_b64encode(body).decode().rstrip("=")
    return f"{encoded}.{_sign(encoded.encode())}"


def read_session(value: str | None) -> int | None:
    if not value or "." not in value:
        return None
    encoded, signature = value.rsplit(".", 1)
    if not hmac.compare_digest(signature, _sign(encoded.encode())):
        return None
    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
    except Exception:
        return None
    if data.get("exp", 0) < time.time():
        return None
    return int(data["uid"]) if data.get("uid") else None
