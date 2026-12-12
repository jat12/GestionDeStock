from urllib.parse import urlparse

import requests
from flask import current_app


class FedaPayError(Exception):
    pass


def _api_base_url():
    # Le bac à sable et la production ont des hôtes API distincts.
    environment = current_app.config.get("FEDAPAY_ENVIRONMENT", "sandbox")
    if environment == "sandbox":
        return "https://sandbox-api.fedapay.com/v1"
    if environment == "live":
        return "https://api.fedapay.com/v1"
    raise FedaPayError("L'environnement FedaPay doit être sandbox ou live")


def fedapay_request(method, path, payload=None):
    secret_key = current_app.config.get("FEDAPAY_SECRET_KEY", "")
    if not secret_key:
        raise FedaPayError("La clé secrète FedaPay n'est pas configurée")

    try:
        response = requests.request(
            method,
            f"{_api_base_url()}{path}",
            headers={"Authorization": f"Bearer {secret_key}"},
            json=payload,
            timeout=20,
        )
    except requests.RequestException as error:
        raise FedaPayError("FedaPay est momentanément inaccessible") from error

    if not response.ok:
        raise FedaPayError(f"FedaPay a refusé la demande (HTTP {response.status_code})")
    try:
        result = response.json()
    except ValueError as error:
        raise FedaPayError("Réponse FedaPay invalide") from error
    if not isinstance(result, dict):
        raise FedaPayError("Réponse FedaPay invalide")

    # L'API peut envelopper la ressource sous une clé selon l'endpoint appelé.
    for key in ("v1/transaction", "v1/token", "transaction", "token", "data"):
        nested = result.get(key)
        if isinstance(nested, dict):
            return nested
    return result


def create_payment_link(order, user, callback_url):
    names = user.name.strip().split(maxsplit=1)
    customer = {"email": user.email}
    if names:
        customer["firstname"] = names[0]
    if len(names) > 1:
        customer["lastname"] = names[1]

    transaction = fedapay_request(
        "POST",
        "/transactions",
        {
            "description": f"Commande #{order.id}",
            "amount": int(order.total),
            "currency": {"iso": "XOF"},
            "callback_url": callback_url,
            "custom_metadata": {"order_id": order.id},
            "customer": customer,
        },
    )
    transaction_id = transaction.get("id")
    if not transaction_id:
        raise FedaPayError("FedaPay n'a pas retourné de référence de transaction")

    token = fedapay_request("POST", f"/transactions/{transaction_id}/token")
    payment_url = token.get("url")
    parsed_url = urlparse(payment_url or "")
    # Empêche de rediriger le client vers une URL qui ne vient pas de FedaPay.
    if (
        parsed_url.scheme != "https"
        or not parsed_url.hostname
        or not (
            parsed_url.hostname == "fedapay.com"
            or parsed_url.hostname.endswith(".fedapay.com")
        )
    ):
        raise FedaPayError("FedaPay n'a pas retourné de lien de paiement valide")
    return payment_url
