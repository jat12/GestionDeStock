from .service import process_inbound_message

DEMO_MESSAGES = [
    {
        "wa_id": "22997000000",
        "name": "Awa Client",
        "text": "Bonjour, mon produit ref AB-123 est cassé et ne fonctionne plus. Je suis très déçue.",
        "wa_message_id": "demo.1",
    },
    {
        "wa_id": "22996000000",
        "name": "Koffi Mensah",
        "text": "Je n'ai pas reçu mon colis, la livraison est en retard.",
        "wa_message_id": "demo.2",
    },
    {
        "wa_id": "22995000000",
        "name": "Fatou Diallo",
        "text": "URGENT : mon appareil a pris feu, danger !",
        "wa_message_id": "demo.3",
    },
    {
        "wa_id": "22994000000",
        "name": "Simple Curieux",
        "text": "Quel est le prix de la livraison ?",
        "wa_message_id": "demo.4",
    },
]


def seed_demo_data():
    created = 0
    for message in DEMO_MESSAGES:
        result = process_inbound_message(
            wa_id=message["wa_id"],
            text=message["text"],
            name=message["name"],
            phone=message["wa_id"],
            wa_message_id=message["wa_message_id"],
        )
        if result and not isinstance(result, int):
            created += 1
    return created
