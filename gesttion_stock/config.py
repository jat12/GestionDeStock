import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'stock.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    WHATSAPP_VERIFY_TOKEN = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
    WHATSAPP_ACCESS_TOKEN = os.environ.get("WHATSAPP_ACCESS_TOKEN", "")
    WHATSAPP_APP_SECRET = os.environ.get("WHATSAPP_APP_SECRET", "")
    WHATSAPP_PHONE_NUMBER_ID = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
    WHATSAPP_API_VERSION = os.environ.get("WHATSAPP_API_VERSION", "v21.0")
    WHATSAPP_DB_PATH = os.environ.get(
        "WHATSAPP_DB_PATH", str(BASE_DIR / "whatsapp_sav.db")
    )
    FEDAPAY_SECRET_KEY = os.environ.get("FEDAPAY_SECRET_KEY", "")
    FEDAPAY_ENVIRONMENT = os.environ.get("FEDAPAY_ENVIRONMENT", "sandbox")
    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@local")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
    MOBILE_TOKEN_TTL_HOURS = 12
