import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from cwd, then backend/ (later overrides)
load_dotenv()
_backend_root = Path(__file__).resolve().parent.parent.parent
_env_file = _backend_root / ".env"
if _env_file.is_file():
    load_dotenv(_env_file, override=True)


def _flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes"}


ENV = os.getenv("ENV", "development").lower()
IS_PRODUCTION = ENV == "production"

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
if not JWT_SECRET_KEY:
    if IS_PRODUCTION:
        raise RuntimeError("JWT_SECRET_KEY must be set when ENV=production")
    JWT_SECRET_KEY = "dev-secret-change-in-production"
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = 60 * 24 * 7  # 7 days

CORS_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if o.strip()
]

# Demo login (role only, no password) must be explicitly enabled.
ALLOW_DEMO_LOGIN = _flag("ALLOW_DEMO_LOGIN")

OTP_TTL_MINUTES = 30
OTP_MAX_ATTEMPTS = 5
