import hashlib
import hmac

from flask import current_app, jsonify, render_template, request, redirect, url_for, flash

from .auth import sav_access_required
from .database import get_db
from .service import (
    process_inbound_message,
    record_outbound_message,
    send_whatsapp_text,
    update_ticket_status,
)
from . import whatsapp_bp


def extract_whatsapp_messages(payload):
    messages = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            contacts = value.get("contacts", [])
            names = {
                contact.get("wa_id"): contact.get("profile", {}).get("name", "")
                for contact in contacts
            }
            for message in value.get("messages", []):
                # L'analyseur et les réponses automatiques ne traitent que les messages texte.
                if message.get("type") != "text":
                    continue
                wa_id = message.get("from", "")
                messages.append({
                    "wa_id": wa_id,
                    "name": names.get(wa_id, ""),
                    "phone": wa_id,
                    "text": message.get("text", {}).get("body", ""),
                    "wa_message_id": message.get("id"),
                })
    return messages


@whatsapp_bp.get("/webhook")
def verify_webhook():
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge", "")
    expected = current_app.config.get("WHATSAPP_VERIFY_TOKEN", "")
    if not expected:
        return "Webhook non configuré", 503
    if mode == "subscribe" and token and hmac.compare_digest(token, expected):
        return challenge, 200, {"Content-Type": "text/plain"}
    return "Verification token invalide", 403


@whatsapp_bp.post("/webhook")
def receive_webhook():
    app_secret = current_app.config.get("WHATSAPP_APP_SECRET", "")
    if not app_secret:
        return jsonify({"status": "webhook_non_configure"}), 503
    signature = request.headers.get("X-Hub-Signature-256", "")
    # La signature porte sur les octets reçus, pas sur le JSON re-sérialisé.
    expected = "sha256=" + hmac.new(
        app_secret.encode("utf-8"),
        request.get_data(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return jsonify({"status": "signature_invalide"}), 403
    payload = request.get_json(silent=True) or {}
    processed = []
    for item in extract_whatsapp_messages(payload):
        result = process_inbound_message(
            wa_id=item["wa_id"],
            text=item["text"],
            name=item["name"],
            phone=item["phone"],
            wa_message_id=item["wa_message_id"],
        )
        if result and not isinstance(result, int):
            processed.append(result)
    return jsonify({"status": "ok", "processed": len(processed)}), 200


@whatsapp_bp.get("/")
@sav_access_required
def dashboard():
    status_filter = request.args.get("status", "actif")
    db = get_db()

    where = ""
    params = []
    if status_filter == "actif":
        where = "WHERE t.status IN ('ouvert', 'en_cours')"
    elif status_filter in {"ouvert", "en_cours", "resolu"}:
        where = "WHERE t.status = ?"
        params.append(status_filter)

    tickets = db.execute(
        f"""
        SELECT t.*, c.name AS customer_name, c.phone, c.wa_id,
               (SELECT COUNT(*) FROM messages m WHERE m.customer_id = c.id) AS message_count
        FROM tickets t
        JOIN customers c ON c.id = t.customer_id
        {where}
        ORDER BY
            CASE t.severity
                WHEN 'critique' THEN 1
                WHEN 'haute' THEN 2
                WHEN 'moyenne' THEN 3
                ELSE 4
            END,
            t.created_at DESC
        """,
        params,
    ).fetchall()

    stats = db.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN status IN ('ouvert', 'en_cours') THEN 1 ELSE 0 END) AS active,
            SUM(CASE WHEN severity = 'critique' AND status != 'resolu' THEN 1 ELSE 0 END) AS critical,
            SUM(CASE WHEN status = 'resolu' THEN 1 ELSE 0 END) AS resolved
        FROM tickets
        """
    ).fetchone()

    return render_template(
        "dashboard.html",
        tickets=tickets,
        stats=stats,
        status_filter=status_filter,
    )


@whatsapp_bp.get("/clients/<int:customer_id>")
@sav_access_required
def client_detail(customer_id):
    db = get_db()
    customer = db.execute(
        "SELECT * FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    if not customer:
        flash("Client introuvable", "danger")
        return redirect(url_for("whatsapp_agent.dashboard"))

    messages = db.execute(
        """
        SELECT * FROM messages WHERE customer_id = ?
        ORDER BY received_at ASC, id ASC
        """,
        (customer_id,),
    ).fetchall()
    tickets = db.execute(
        """
        SELECT * FROM tickets WHERE customer_id = ?
        ORDER BY created_at DESC
        """,
        (customer_id,),
    ).fetchall()
    return render_template(
        "client.html",
        customer=customer,
        messages=messages,
        tickets=tickets,
    )


@whatsapp_bp.post("/tickets/<int:ticket_id>/status")
@sav_access_required
def change_ticket_status(ticket_id):
    status = request.form.get("status", "")
    if update_ticket_status(ticket_id, status):
        flash("Statut du ticket mis à jour", "success")
    else:
        flash("Statut invalide", "danger")
    return redirect(request.referrer or url_for("whatsapp_agent.dashboard"))


@whatsapp_bp.post("/tickets/<int:ticket_id>/reply")
@sav_access_required
def reply_to_ticket(ticket_id):
    body = request.form.get("body", "").strip()
    if not body:
        flash("Le message ne peut pas être vide", "danger")
        return redirect(request.referrer or url_for("whatsapp_agent.dashboard"))

    db = get_db()
    ticket = db.execute(
        """
        SELECT t.*, c.wa_id FROM tickets t
        JOIN customers c ON c.id = t.customer_id
        WHERE t.id = ?
        """,
        (ticket_id,),
    ).fetchone()
    if not ticket:
        flash("Ticket introuvable", "danger")
        return redirect(url_for("whatsapp_agent.dashboard"))

    result = send_whatsapp_text(ticket["wa_id"], body, current_app.config)
    if result["sent"]:
        record_outbound_message(ticket["customer_id"], body)
        update_ticket_status(ticket_id, "en_cours")
        flash("Réponse envoyée sur WhatsApp", "success")
    else:
        flash(f"Envoi WhatsApp impossible : {result['reason']}", "warning")
    return redirect(url_for("whatsapp_agent.client_detail", customer_id=ticket["customer_id"]))
