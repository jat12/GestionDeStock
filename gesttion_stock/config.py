import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MAX_PRODUCT_IMAGE_BYTES = 2 * 1024 * 1024


def _required_production_value(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} doit être configuré en production.")
    return value


class Config:
    APP_ENV = os.environ.get(
        "APP_ENV", os.environ.get("FLASK_ENV", "development")
    ).strip().lower()
    if APP_ENV not in {"development", "production"}:
        raise RuntimeError("APP_ENV doit être 'development' ou 'production'.")

    IS_PRODUCTION = APP_ENV == "production"
    if IS_PRODUCTION:
        SECRET_KEY = _required_production_value("SECRET_KEY")
        if len(SECRET_KEY) < 32:
            raise RuntimeError("SECRET_KEY doit contenir au moins 32 caractères.")
        DATABASE_URL = _required_production_value("DATABASE_URL")
        ADMIN_EMAIL = _required_production_value("ADMIN_EMAIL")
        ADMIN_PASSWORD = _required_production_value("ADMIN_PASSWORD")
        if len(ADMIN_PASSWORD) < 12:
            raise RuntimeError("ADMIN_PASSWORD doit contenir au moins 12 caractères.")
        WHATSAPP_DB_PATH = _required_production_value("WHATSAPP_DB_PATH")
        FEDAPAY_SECRET_KEY = _required_production_value("FEDAPAY_SECRET_KEY")
        FEDAPAY_ENVIRONMENT = os.environ.get("FEDAPAY_ENVIRONMENT", "").strip()
        if FEDAPAY_ENVIRONMENT != "live":
            raise RuntimeError("FEDAPAY_ENVIRONMENT doit être 'live' en production.")
    else:
        SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
        DATABASE_URL = os.environ.get(
            "DATABASE_URL", f"sqlite:///{BASE_DIR / 'stock.db'}"
        )
        ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@local")
        ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
        WHATSAPP_DB_PATH = os.environ.get(
            "WHATSAPP_DB_PATH", str(BASE_DIR / "whatsapp_sav.db")
        )
        FEDAPAY_SECRET_KEY = os.environ.get("FEDAPAY_SECRET_KEY", "")
        FEDAPAY_ENVIRONMENT = os.environ.get("FEDAPAY_ENVIRONMENT", "sandbox")

    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace(
            "postgres://", "postgresql+psycopg://", 1
        )
    elif DATABASE_URL.startswith("postgresql://"):
        DATABASE_URL = DATABASE_URL.replace(
            "postgresql://", "postgresql+psycopg://", 1
        )

    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    WHATSAPP_VERIFY_TOKEN = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
    WHATSAPP_ACCESS_TOKEN = os.environ.get("WHATSAPP_ACCESS_TOKEN", "")
    WHATSAPP_APP_SECRET = os.environ.get("WHATSAPP_APP_SECRET", "")
    WHATSAPP_PHONE_NUMBER_ID = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
    WHATSAPP_API_VERSION = os.environ.get("WHATSAPP_API_VERSION", "v21.0")
    MOBILE_TOKEN_TTL_HOURS = 12
    PROXY_FIX_ENABLED = os.environ.get("TRUST_PROXY", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }

    SESSION_COOKIE_SECURE = IS_PRODUCTION
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
