import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import create_app  # noqa: E402
from whatsapp_agent.analyzer import analyze_message  # noqa: E402


CASES = [
    (
        "Bonjour, mon produit ref AB-123 est tombé en panne après 2 jours, très déçu",
        True,
        "produit_defectueux",
        "haute",
        "AB-123",
    ),
    (
        "Je n'ai pas reçu mon colis, la livraison est en retard",
        True,
        "livraison",
        "moyenne",
        "",
    ),
    (
        "Je veux un remboursement, produit non conforme",
        True,
        "remboursement",
        "moyenne",
        "",
    ),
    (
        "Quel est le prix de ce produit ?",
        False,
        "autre",
        "faible",
        "",
    ),
    (
        "URGENT : mon appareil a pris feu, danger !",
        True,
        "produit_defectueux",
        "critique",
        "",
    ),
]


def main():
    for text, is_issue, category, severity, product_ref in CASES:
        result = analyze_message(text)
        assert result["is_issue"] is is_issue, (text, result)
        assert result["category"] == category, (text, result)
        assert result["severity"] == severity, (text, result)
        assert result["product_ref"] == product_ref, (text, result)

    with tempfile.TemporaryDirectory() as tmp_dir:
        app = create_app()
        app.config.update(
            TESTING=True,
            WHATSAPP_DB_PATH=os.path.join(tmp_dir, "sav_test.db"),
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        )
        with app.app_context():
            from whatsapp_agent.database import get_db, init_db
            from whatsapp_agent.service import process_inbound_message

            init_db()
            result = process_inbound_message(
                wa_id="33600000001",
                text="Mon article ref AB-123 est cassé, je veux un remboursement",
                name="Client Test",
                phone="33600000001",
                wa_message_id="wamid.test.1",
            )
            assert result["ticket_id"] is not None
            duplicate = process_inbound_message(
                wa_id="33600000001",
                text="Mon article ref AB-123 est cassé, je veux un remboursement",
                name="Client Test",
                phone="33600000001",
                wa_message_id="wamid.test.1",
            )
            assert isinstance(duplicate, int)

            db = get_db()
            ticket = db.execute("SELECT * FROM tickets").fetchone()
            assert ticket is not None
            assert ticket["product_ref"] == "AB-123"
            assert ticket["status"] == "ouvert"

    print("TESTS_AGENT_OK")


if __name__ == "__main__":
    main()
