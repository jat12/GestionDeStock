import requests

from .analyzer import analyze_message
from .database import get_db


def normalize_phone(phone):
    return "".join(char for char in (phone or "") if char.isdigit())


def upsert_customer(wa_id, name="", phone=""):
    db = get_db()
    customer = db.execute(
        "SELECT * FROM customers WHERE wa_id = ?", (wa_id,)
    ).fetchone()
    if customer:
        # Les métadonnées vides d'un webhook ne doivent pas effacer les infos déjà connues.
        db.execute(
            """
            UPDATE customers
            SET name = COALESCE(NULLIF(?, ''), name),
                phone = COALESCE(NULLIF(?, ''), phone),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (name, phone, customer["id"]),
        )
        db.commit()
        return customer["id"]

    cursor = db.execute(
        "INSERT INTO customers (wa_id, name, phone) VALUES (?, ?, ?)",
        (wa_id, name, phone),
    )
    db.commit()
    return cursor.lastrowid


def process_inbound_message(wa_id, text, name="", phone="", wa_message_id=None):
    if not text or not text.strip():
        return None

    db = get_db()
    if wa_message_id:
        # Meta peut renvoyer le même événement ; son ID rend le traitement idempotent.
        existing = db.execute(
            "SELECT id FROM messages WHERE wa_message_id = ?", (wa_message_id,)
        ).fetchone()
        if existing:
            return existing["id"]

    customer_id = upsert_customer(wa_id, name=name, phone=phone)
    analysis = analyze_message(text)
    cursor = db.execute(
        """
        INSERT INTO messages (
            wa_message_id, customer_id, direction, body, category,
            severity, is_issue, product_ref
        ) VALUES (?, ?, 'inbound', ?, ?, ?, ?, ?)
        """,
        (
            wa_message_id,
            customer_id,
            text.strip(),
            analysis["category"],
            analysis["severity"],
            int(analysis["is_issue"]),
            analysis["product_ref"],
        ),
    )
    message_id = cursor.lastrowid

    ticket_id = None
    if analysis["is_issue"]:
        open_ticket = db.execute(
            """
            SELECT id FROM tickets
            WHERE customer_id = ? AND status IN ('ouvert', 'en_cours')
            ORDER BY created_at DESC LIMIT 1
            """,
            (customer_id,),
        ).fetchone()
        if open_ticket:
            # Regroupe les nouveaux messages dans le ticket actif du client au lieu d'en créer un autre.
            ticket_id = open_ticket["id"]
            db.execute(
                """
                UPDATE tickets
                SET category = ?, severity = ?, product_ref = ?,
                    summary = ?, suggested_reply = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    analysis["category"],
                    analysis["severity"],
                    analysis["product_ref"],
                    analysis["summary"],
                    analysis["suggested_reply"],
                    ticket_id,
                ),
            )
        else:
            ticket_cursor = db.execute(
                """
                INSERT INTO tickets (
                    customer_id, message_id, product_ref, category,
                    severity, summary, suggested_reply
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    customer_id,
                    message_id,
                    analysis["product_ref"],
                    analysis["category"],
                    analysis["severity"],
                    analysis["summary"],
                    analysis["suggested_reply"],
                ),
            )
            ticket_id = ticket_cursor.lastrowid

    db.commit()
    return {
        "message_id": message_id,
        "ticket_id": ticket_id,
        "analysis": analysis,
    }


def record_outbound_message(customer_id, body):
    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO messages (customer_id, direction, body)
        VALUES (?, 'outbound', ?)
        """,
        (customer_id, body),
    )
    db.commit()
    return cursor.lastrowid


def send_whatsapp_text(recipient_wa_id, body, config):
    token = config.get("WHATSAPP_ACCESS_TOKEN", "")
    phone_number_id = config.get("WHATSAPP_PHONE_NUMBER_ID", "")
    if not token or not phone_number_id:
        return {
            "sent": False,
            "reason": "WHATSAPP_ACCESS_TOKEN ou WHATSAPP_PHONE_NUMBER_ID manquant",
        }

    url = (
        f"https://graph.facebook.com/{config.get('WHATSAPP_API_VERSION', 'v21.0')}"
        f"/{phone_number_id}/messages"
    )
    response = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json={
            "messaging_product": "whatsapp",
            "to": normalize_phone(recipient_wa_id),
            "type": "text",
            "text": {"preview_url": False, "body": body},
        },
        timeout=20,
    )
    if response.ok:
        return {"sent": True, "response": response.json()}
    return {"sent": False, "reason": response.text, "status": response.status_code}


def update_ticket_status(ticket_id, status):
    if status not in {"ouvert", "en_cours", "resolu"}:
        return False
    db = get_db()
    db.execute(
        "UPDATE tickets SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (status, ticket_id),
    )
    db.commit()
    return True
