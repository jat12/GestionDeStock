from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from functools import wraps
import hashlib
import secrets

from flask import current_app, g, jsonify, redirect, request, url_for
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from models import (
    MobileSession,
    Order,
    OrderItem,
    PaymentAttempt,
    Product,
    ROLE_ADMIN,
    ROLE_CLIENT,
    ROLE_VENDEUR,
    User,
)
from orders.payment import FedaPayError, create_payment, verify_and_apply_payment

from . import mobile_api_bp


def _error(message, status):
    return jsonify({"error": message}), status


def mobile_token_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            return _error("Authentification requise", 401)

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        mobile_session = MobileSession.query.filter(
            MobileSession.token_hash == token_hash,
            MobileSession.expires_at > datetime.utcnow(),
        ).first()
        if not mobile_session:
            return _error("Session invalide ou expirée", 401)

        user = db.session.get(User, mobile_session.user_id)
        if not user:
            db.session.delete(mobile_session)
            db.session.commit()
            return _error("Compte introuvable", 401)

        g.mobile_user = user
        g.mobile_session = mobile_session
        return view(*args, **kwargs)

    return wrapped


def _serialize_product(product):
    return {
        "id": product.id,
        "sku": product.sku,
        "name": product.name,
        "price": round(product.price, 2),
        "stock": product.stock,
    }


def _serialize_order(order, include_customer=False):
    result = {
        "id": order.id,
        "status": order.status,
        "total": round(order.total, 2),
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "items": [
            {
                "product_id": item.product_id,
                "product_name": item.product.name,
                "quantity": item.quantity,
                "unit_price": round(item.unit_price, 2),
            }
            for item in order.items
        ],
    }
    if order.payment_attempt:
        result["payment_status"] = order.payment_attempt.status
    if include_customer:
        result["customer_name"] = order.user.name
    return result


@mobile_api_bp.post("/auth/login")
def login():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("Corps JSON requis", 400)
    email = payload.get("email")
    password = payload.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        return _error("Email et mot de passe requis", 400)

    user = User.query.filter_by(email=email.strip().lower()).first()
    if not user or not user.check_password(password) or password == "admin":
        return _error("Identifiants invalides", 401)

    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.utcnow() + timedelta(
        hours=current_app.config["MOBILE_TOKEN_TTL_HOURS"]
    )
    db.session.query(MobileSession).filter(
        MobileSession.expires_at <= datetime.utcnow()
    ).delete(synchronize_session=False)
    db.session.add(
        MobileSession(
            user_id=user.id,
            token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
            expires_at=expires_at,
        )
    )
    db.session.commit()
    return jsonify(
        {
            "access_token": raw_token,
            "expires_at": expires_at.isoformat() + "Z",
            "user": {"id": user.id, "name": user.name, "role": user.role},
        }
    )


@mobile_api_bp.post("/auth/logout")
@mobile_token_required
def logout():
    db.session.delete(g.mobile_session)
    db.session.commit()
    return jsonify({"status": "ok"})


@mobile_api_bp.get("/products")
@mobile_token_required
def list_products():
    products = Product.query.order_by(Product.name.asc()).all()
    return jsonify({"products": [_serialize_product(product) for product in products]})


@mobile_api_bp.get("/orders")
@mobile_token_required
def list_orders():
    user = g.mobile_user
    query = Order.query
    include_customer = user.role in {ROLE_ADMIN, ROLE_VENDEUR}
    if not include_customer:
        query = query.filter_by(user_id=user.id)
    orders = query.order_by(Order.created_at.desc()).all()
    return jsonify(
        {
            "orders": [
                _serialize_order(order, include_customer=include_customer)
                for order in orders
            ]
        }
    )


@mobile_api_bp.post("/orders")
@mobile_token_required
def create_order():
    user = g.mobile_user
    if user.role != ROLE_CLIENT:
        return _error("Seuls les clients peuvent passer une commande", 403)

    payload = request.get_json(silent=True)
    lines = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(lines, list) or not lines or len(lines) > 100:
        return _error("La commande doit contenir entre 1 et 100 articles", 400)

    quantities = {}
    for line in lines:
        if not isinstance(line, dict):
            return _error("Ligne de commande invalide", 400)
        product_id = line.get("product_id")
        quantity = line.get("quantity")
        if (
            type(product_id) is not int
            or product_id <= 0
            or type(quantity) is not int
            or quantity <= 0
            or quantity > 999
        ):
            return _error("Identifiant ou quantité invalide", 400)
        quantities[product_id] = quantities.get(product_id, 0) + quantity

    products = []
    total = Decimal("0")
    for product_id, quantity in quantities.items():
        product = db.session.get(Product, product_id)
        if not product:
            return _error("Un produit demandé n'existe plus", 404)
        if product.stock < quantity:
            return _error(f"Stock insuffisant pour {product.name}", 409)
        products.append((product, quantity))
        total += Decimal(str(product.price)) * quantity

    amount = int(total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if amount <= 0:
        return _error("Le montant doit être supérieur à zéro", 400)

    order = Order(user=user, status="paiement_en_attente", total=amount)
    db.session.add(order)
    try:
        for product, quantity in products:
            db.session.add(
                OrderItem(
                    order=order,
                    product=product,
                    quantity=quantity,
                    unit_price=round(product.price, 2),
                )
            )
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Échec d'enregistrement de la commande mobile")
        return _error("Impossible d'enregistrer la commande", 500)

    callback_url = url_for(
        "mobile_api.payment_callback",
        order_id=order.id,
        _external=True,
    )
    try:
        payment_url, transaction_id = create_payment(order, user, callback_url)
        db.session.add(
            PaymentAttempt(
                order_id=order.id,
                provider="fedapay",
                transaction_id=transaction_id,
            )
        )
        db.session.commit()
    except FedaPayError as error:
        db.session.rollback()
        order.status = "paiement_echoue"
        db.session.commit()
        return _error(f"Impossible d'initialiser le paiement : {error}", 502)
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Échec d'enregistrement du paiement mobile")
        order.status = "paiement_echoue"
        db.session.commit()
        return _error("Impossible d'enregistrer le paiement", 500)

    return (
        jsonify(
            {
                "order": _serialize_order(order),
                "payment_url": payment_url,
            }
        ),
        201,
    )


@mobile_api_bp.post("/orders/<int:order_id>/verify-payment")
@mobile_token_required
def verify_order_payment(order_id):
    user = g.mobile_user
    query = Order.query.filter_by(id=order_id)
    if user.role == ROLE_CLIENT:
        query = query.filter_by(user_id=user.id)
    order = query.first()
    if not order:
        return _error("Commande introuvable", 404)
    try:
        status = verify_and_apply_payment(order)
    except FedaPayError as error:
        return _error(str(error), 502)
    return jsonify({"order_id": order.id, "status": status})


@mobile_api_bp.get("/payments/fedapay/callback/<int:order_id>")
def payment_callback(order_id):
    order = db.session.get(Order, order_id)
    if not order:
        return _error("Commande introuvable", 404)
    transaction_id = request.args.get("id") or request.args.get("transaction_id")
    attempt = PaymentAttempt.query.filter_by(order_id=order.id).first()
    if not transaction_id or not attempt or transaction_id != attempt.transaction_id:
        return _error("Référence de paiement invalide", 400)
    try:
        verify_and_apply_payment(order)
    except FedaPayError:
        current_app.logger.exception("Échec de vérification du retour FedaPay")
        return redirect(url_for("index"))
    return redirect(url_for("index"))
