import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    for env_file in (ROOT / ".env", ROOT / "backend" / ".env"):
        if not env_file.exists():
            continue
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def get(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


DATABASE_PATH = Path(get("DATABASE_PATH", str(ROOT / "backend" / "app.db")))
UPLOAD_DIR = Path(get("UPLOAD_DIR", str(ROOT / "uploads")))
COVER_DIR = Path(get("COVER_DIR", str(ROOT / "covers")))
FRONTEND_ORIGIN = get("FRONTEND_ORIGIN", "http://localhost:5173")
SESSION_SECRET = get("SESSION_SECRET", "dev-only-change-me")
SESSION_COOKIE = "session"
GOOGLE_CLIENT_ID = get("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = get("GOOGLE_CLIENT_SECRET")
SARVAM_API_KEY = get("SARVAM_API_KEY")
SARVAM_MODEL = get("SARVAM_MODEL", "glm5.3-flash")
AI_HOURLY_LIMIT = int(get("AI_HOURLY_LIMIT", "20"))
MAX_UPLOAD_MB = int(get("MAX_UPLOAD_MB", "100"))
