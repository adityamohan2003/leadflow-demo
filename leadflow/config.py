"""Settings, all read from environment variables (see .env.example)."""
import os

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv is optional
    pass


def _env(name, default=""):
    return os.environ.get(name, default).strip()


GEMINI_API_KEY = _env("GEMINI_API_KEY")
GEMINI_MODEL = _env("GEMINI_MODEL", "gemini-flash-latest")
GEMINI_FALLBACK_MODEL = _env("GEMINI_FALLBACK_MODEL", "gemini-flash-lite-latest")
AI_TIMEOUT_SECONDS = float(_env("AI_TIMEOUT_SECONDS", "20"))

SMTP_HOST = _env("SMTP_HOST")
SMTP_PORT = int(_env("SMTP_PORT", "587") or 587)
SMTP_USER = _env("SMTP_USER")
SMTP_PASSWORD = _env("SMTP_PASSWORD")
FROM_EMAIL = _env("FROM_EMAIL") or SMTP_USER
SALES_EMAIL = _env("SALES_EMAIL")

# Safety: real emails only go to these addresses. Everything else is kept as a
# preview in the Outbox, so a public demo form can never be used to spam people.
ALLOWED_RECIPIENTS = {
    e.strip().lower()
    for e in _env("ALLOWED_RECIPIENTS", SALES_EMAIL).split(",")
    if e.strip()
}

DASHBOARD_PASSWORD = _env("DASHBOARD_PASSWORD", "demo123")
SECRET_KEY = _env("SECRET_KEY", "change-me-in-production")
DATABASE_PATH = _env("DATABASE_PATH", os.path.join("instance", "leadflow.db"))

SALES_TEAM = [s.strip() for s in _env("SALES_TEAM", "Priya,Tom").split(",") if s.strip()]
COMMISSION_RATE = float(_env("COMMISSION_RATE", "0.05"))  # 5% developer commission
CASHBACK_SHARE = float(_env("CASHBACK_SHARE", "0.5"))  # 50% shared with the buyer


def ai_enabled():
    return bool(GEMINI_API_KEY)


def smtp_enabled():
    return bool(SMTP_HOST and SMTP_USER and SMTP_PASSWORD)
