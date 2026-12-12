import hashlib
import hmac
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

TMP_DIR = tempfile.mkdtemp(prefix="sav_integration_")
os.environ["WHATSAPP_DB_PATH"] = os.path.join(TMP_DIR, "sav_test.db")
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["WHATSAPP_VERIFY_TOKEN"] = "test-verify-token"
os.environ["WHATSAPP_APP_SECRET"] = "test-meta-app-secret"

from app import create_app  # noqa: E402
from extensions import db as sqlalchemy_db  # noqa: E402
from models import ROLE_ADMIN, User  # noqa: E402


def build_webhook_payload(text, name="Awa Client", wa_id="22997000000", message_id="wamid.integration.1"):
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "123456789",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"phone_number_id": "111"},
                            "contacts": [{"profile": {"name": name}, "wa_id": wa_id}],
                            "messages": [
                                {
                                    "from": wa_id,
                                    "id": message_id,
                                    "timestamp": "1710000000",
                                    "type": "text",
                                    "text": {"body": text},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


def post_signed_webhook(client, payload):
    body = json.dumps(payload).encode("utf-8")
    signature = hmac.new(
        os.environ["WHATSAPP_APP_SECRET"].encode("utf-8"),
        body,
        hashlib.sha256,
    ).hexdigest()
    return client.post(
        "/whatsapp/webhook",
        data=body,
        content_type="application/json",
        headers={"X-Hub-Signature-256": f"sha256={signature}"},
    )


def main():
    try:
        app = create_app()
        app.config.update(TESTING=True)
        client = app.test_client()

        with app.app_context():
            sqlalchemy_db.create_all()
            legacy_admin = User(name="Admin", email="admin@local", role=ROLE_ADMIN)
            legacy_admin.set_password("admin")
            sqlalchemy_db.session.add(legacy_admin)
            sqlalchemy_db.session.commit()

        response = client.get("/login")
        with client.session_transaction() as session:
            login_csrf = session["csrf_token"]
        response = client.post(
            "/login",
            data={
                "email": "admin@local",
                "password": "admin",
                "csrf_token": login_csrf,
            },
            follow_redirects=True,
        )
        assert b"mot de passe administrateur par d" in response.data

        app.config["ADMIN_EMAIL"] = "admin@local"
        result = app.test_cli_runner().invoke(args=["init-db"])
        assert result.exit_code != 0
        app.config["ADMIN_PASSWORD"] = "short"
        result = app.test_cli_runner().invoke(args=["init-db"])
        assert result.exit_code != 0
        app.config["ADMIN_PASSWORD"] = "secure-test-admin-password"
        result = app.test_cli_runner().invoke(args=["init-db"])
        assert result.exit_code == 0, result.output
        with app.app_context():
            legacy_admin = User.query.filter_by(email="admin@local").one()
            assert legacy_admin.check_password("secure-test-admin-password")
            assert not legacy_admin.check_password("admin")

        response = client.get("/whatsapp/")
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]

        app.config["WHATSAPP_VERIFY_TOKEN"] = ""
        response = client.get(
            "/whatsapp/webhook?hub.mode=subscribe"
            "&hub.verify_token=test-verify-token&hub.challenge=challenge123"
        )
        assert response.status_code == 503
        app.config["WHATSAPP_VERIFY_TOKEN"] = "test-verify-token"
        response = client.get(
            "/whatsapp/webhook?hub.mode=subscribe"
            "&hub.verify_token=test-verify-token&hub.challenge=challenge123"
        )
        assert response.status_code == 200
        assert response.get_data(as_text=True) == "challenge123"

        payload = build_webhook_payload(
            "Bonjour, mon produit ref AB-123 est cassé et ne fonctionne plus. Je suis très déçu."
        )
        app.config["WHATSAPP_APP_SECRET"] = ""
        response = client.post("/whatsapp/webhook", json=payload)
        assert response.status_code == 503
        app.config["WHATSAPP_APP_SECRET"] = "test-meta-app-secret"
        response = client.post(
            "/whatsapp/webhook",
            data=json.dumps(payload),
            content_type="application/json",
            headers={"X-Hub-Signature-256": "sha256=invalid"},
        )
        assert response.status_code == 403
        response = post_signed_webhook(client, payload)
        assert response.status_code == 200
        assert response.get_json()["processed"] == 1

        payload_2 = build_webhook_payload(
            "Quel est le prix de la livraison ?",
            name="Simple Curieux",
            wa_id="22997000001",
            message_id="wamid.integration.2",
        )
        post_signed_webhook(client, payload_2)

        with app.app_context():
            from whatsapp_agent.database import get_db

            agent_db = get_db()
            ticket = agent_db.execute(
                """
                SELECT t.*, c.name, c.phone FROM tickets t
                JOIN customers c ON c.id = t.customer_id
                """
            ).fetchone()
            assert ticket is not None
            assert ticket["name"] == "Awa Client"
            assert ticket["product_ref"] == "AB-123"
            assert ticket["severity"] == "haute"
            assert ticket["status"] == "ouvert"
            assert ticket["category"] == "produit_defectueux"

            customer_count = agent_db.execute(
                "SELECT COUNT(*) AS n FROM customers"
            ).fetchone()["n"]
            assert customer_count == 2, customer_count
            message_count = agent_db.execute(
                "SELECT COUNT(*) AS n FROM messages"
            ).fetchone()["n"]
            assert message_count == 2, message_count

            sqlalchemy_db.create_all()
            user = User(name="Admin", email="admin@test.local", role=ROLE_ADMIN)
            user.set_password("secret")
            sqlalchemy_db.session.add(user)
            sqlalchemy_db.session.commit()

            ticket_id = ticket["id"]
            customer_id = ticket["customer_id"]
            user_id = user.id

        with client.session_transaction() as session:
            session["_user_id"] = str(user_id)
            session["_fresh"] = True
            session["csrf_token"] = "integration-csrf-token"

        response = client.get("/whatsapp/")
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "Awa Client" in html
        assert "AB-123" in html
        assert "Simple Curieux" not in html

        response = client.get(f"/whatsapp/clients/{customer_id}")
        assert response.status_code == 200
        assert "Bonjour, mon produit ref AB-123" in response.get_data(as_text=True)

        response = client.post(
            f"/whatsapp/tickets/{ticket_id}/status",
            data={"status": "resolu", "csrf_token": "integration-csrf-token"},
            follow_redirects=True,
        )
        assert response.status_code == 200

        with app.app_context():
            from whatsapp_agent.database import get_db

            ticket = get_db().execute(
                "SELECT status FROM tickets WHERE id = ?", (ticket_id,)
            ).fetchone()
            assert ticket["status"] == "resolu"

        response = client.get("/whatsapp/?status=resolu")
        assert "Awa Client" in response.get_data(as_text=True)

        response = post_signed_webhook(client, {"invalid": True})
        assert response.status_code == 200
        assert response.get_json()["processed"] == 0

        print("TESTS_INTEGRATION_OK")
    finally:
        shutil.rmtree(TMP_DIR, ignore_errors=True)


if __name__ == "__main__":
    main()
