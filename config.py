"""Application configuration — loaded from environment variables / .env"""

from pydantic_settings import BaseSettings
from typing import List
from functools import lru_cache


class Settings(BaseSettings):
    # ── App ──────────────────────────────────────────────────────
    APP_NAME: str = "J Lalrinmawia Dream Land"
    ENV: str = "development"          # development | production
    SECRET_KEY: str = "CHANGE_ME_IN_PRODUCTION_32_CHARS_MIN"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7   # 7 days

    # ── Database ─────────────────────────────────────────────────
    MONGODB_URL: str = "mongodb://localhost:27017"
    DB_NAME: str = "dreamland_db"

    # ── AI / LLM ─────────────────────────────────────────────────
    ANTHROPIC_API_KEY: str = ""       # Claude AI
    OPENAI_API_KEY: str = ""          # fallback

    # ── Email (Resend or SMTP) ────────────────────────────────────
    RESEND_API_KEY: str = ""
    FROM_EMAIL: str = "reservations@jlalrinmawia.com"
    ADMIN_EMAIL: str = "jlalrinmawia87@gmail.com"

    # ── WhatsApp (Twilio) ─────────────────────────────────────────
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_WHATSAPP_FROM: str = "whatsapp:+14155238886"
    HOTEL_WHATSAPP: str = "whatsapp:+919387732547"

    # ── Payments ─────────────────────────────────────────────────
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""

    # ── CORS / Hosts ─────────────────────────────────────────────
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
        "https://jlalrinmawia-dreamland.netlify.app",
        "https://jlalrinmawia-dreamland.vercel.app",
    ]
    ALLOWED_HOSTS: List[str] = ["*"]

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
