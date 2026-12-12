import importlib
import os
import tempfile
from unittest.mock import patch

import config


def main():
    with patch.dict(os.environ, {"FLASK_ENV": "production"}, clear=True):
        try:
            importlib.reload(config)
        except RuntimeError as error:
            assert "SECRET_KEY" in str(error)
        else:
            raise AssertionError("Production accepted a missing SECRET_KEY")

    with tempfile.TemporaryDirectory(prefix="stock_production_") as tmp_dir:
        settings = {
            "APP_ENV": "production",
            "SECRET_KEY": "test-production-key-with-more-than-32-characters",
            "DATABASE_URL": "postgres://user:pass@db.example/stock",
            "ADMIN_EMAIL": "admin@example.test",
            "ADMIN_PASSWORD": "secure-test-password",
            "WHATSAPP_DB_PATH": os.path.join(tmp_dir, "whatsapp.db"),
            "FEDAPAY_ENVIRONMENT": "live",
            "FEDAPAY_SECRET_KEY": "test-live-key",
            "TRUST_PROXY": "true",
        }
        with patch.dict(os.environ, settings, clear=True):
            production_config = importlib.reload(config).Config
            assert production_config.IS_PRODUCTION
            assert production_config.SESSION_COOKIE_SECURE
            assert production_config.SQLALCHEMY_DATABASE_URI.startswith(
                "postgresql+psycopg://"
            )

            with patch.dict(
                os.environ,
                {"DATABASE_URL": "sqlite:///:memory:"},
            ):
                importlib.reload(config)
                _run_production_smoke_test()
    print("TESTS_PRODUCTION_OK")


def _run_production_smoke_test():
    from flask import Flask
    from app import app as vercel_app, create_app
    from werkzeug.middleware.proxy_fix import ProxyFix

    assert isinstance(vercel_app, Flask)
    from run import app as wsgi_app

    assert wsgi_app is vercel_app
    app = create_app()
    assert isinstance(app.wsgi_app, ProxyFix)
    result = app.test_cli_runner().invoke(args=["init-db"])
    assert result.exit_code == 0, result.output
    assert app.test_client().get("/health").status_code == 200


if __name__ == "__main__":
    main()
