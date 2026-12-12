from decimal import Decimal, ROUND_HALF_UP

from flask import render_template, request, redirect, url_for, flash, session
from flask_login import login_required, current_user
from sqlalchemy.exc import SQLAlchemyError
from extensions import db
from models import Product, Order, OrderItem, StockMovement, ROLE_CLIENT
from .payment import FedaPayError, create_payment_link, fedapay_request

from . import orders_bp


def get_cart():
    cart = session.get("cart", {})
    # Ignore les quantités invalides ou les anciennes entrées mal formées de la session.
    return {
        str(pid): qty
        for pid, qty in cart.items()
        if str(pid).isdigit() and isinstance(qty, int) and qty > 0
    }


def save_cart(cart):
    session["cart"] = cart
    session.modified = True


@orders_bp.route("/cart")
@login_required
def view_cart():
    cart = get_cart()
    items, total = [], 0
    for pid, qty in cart.items():
        product = Product.query.get(int(pid))
        if product:
            subtotal = product.price * qty
            total += subtotal
            items.append({"product": product, "qty": qty, "subtotal": subtotal})
    return render_template("cart.html", items=items, total=total)


@orders_bp.route("/cart/add/<int:pid>", methods=["POST"])
@login_required
def add_to_cart(pid):
    product = Product.query.get_or_404(pid)
    if product.stock <= 0:
        flash("Produit en rupture de stock", "danger")
        return redirect(url_for("products.list_products"))
    cart = get_cart()
    quantity = cart.get(str(pid), 0) + 1
    if quantity > product.stock:
        flash("Quantité demandée supérieure au stock disponible", "danger")
        return redirect(url_for("products.list_products"))
    cart[str(pid)] = quantity
    save_cart(cart)
    flash(f"{product.name} ajouté au panier", "success")
    return redirect(url_for("products.list_products"))


@orders_bp.route("/cart/remove/<int:pid>", methods=["POST"])
@login_required
def remove_from_cart(pid):
    cart = get_cart()
    if str(pid) in cart:
        del cart[str(pid)]
        save_cart(cart)
    return redirect(url_for("orders.view_cart"))


@orders_bp.route("/checkout", methods=["POST"])
@login_required
def checkout():
    if current_user.role != ROLE_CLIENT:
        flash("Seuls les clients peuvent passer des commandes", "danger")
        return redirect(url_for("index"))

    cart = get_cart()
    if not cart:
        flash("Panier vide", "warning")
        return redirect(url_for("products.list_products"))

    products = []
    total = Decimal("0")
    for pid, qty in cart.items():
        product = db.session.get(Product, int(pid))
        if not product:
            save_cart({})
            flash("Un produit du panier n'existe plus", "danger")
            return redirect(url_for("orders.view_cart"))
        if product.stock < qty:
            flash(f"Stock insuffisant pour {product.name}", "danger")
            return redirect(url_for("orders.view_cart"))
        products.append((product, qty))
        total += Decimal(str(product.price)) * qty

    amount = int(total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if amount <= 0:
        flash("Le montant de la commande doit être supérieur à zéro", "danger")
        return redirect(url_for("orders.view_cart"))

    # Le stock n'est décrémenté qu'après confirmation serveur du paiement FedaPay.
    order = Order(user=current_user, status="paiement_en_attente", total=amount)
    db.session.add(order)
    try:
        for product, qty in products:
            item = OrderItem(
                order=order,
                product=product,
                quantity=qty,
                unit_price=round(product.price, 2),
            )
            db.session.add(item)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        flash("Erreur lors de la validation de la commande", "danger")
        return redirect(url_for("orders.view_cart"))

    callback_url = url_for(
        "orders.payment_callback",
        order_id=order.id,
        _external=True,
    )
    try:
        payment_url = create_payment_link(order, current_user, callback_url)
    except FedaPayError as error:
        order.status = "paiement_echoue"
        db.session.commit()
        flash(f"Impossible d'initialiser le paiement : {error}", "danger")
        return redirect(url_for("orders.view_cart"))

    save_cart({})
    return redirect(payment_url)


@orders_bp.route("/payment/callback/<int:order_id>")
@login_required
def payment_callback(order_id):
    order = Order.query.filter_by(
        id=order_id,
        user_id=current_user.id,
    ).first_or_404()
    transaction_id = request.args.get("id") or request.args.get("transaction_id")
    if not transaction_id or not transaction_id.isdigit():
        flash("Référence de paiement manquante. Votre commande reste en attente.", "warning")
        return redirect(url_for("orders.my_orders"))

    try:
        transaction = fedapay_request("GET", f"/transactions/{transaction_id}")
    except FedaPayError as error:
        flash(f"Impossible de vérifier le paiement : {error}", "danger")
        return redirect(url_for("orders.my_orders"))

    metadata = transaction.get("custom_metadata") or transaction.get("metadata") or {}
    try:
        transaction_amount = int(transaction.get("amount"))
    except (TypeError, ValueError):
        transaction_amount = -1
    if (
        # Ne pas se fier au seul retour navigateur : l'API doit confirmer commande et montant.
        not isinstance(metadata, dict)
        or str(metadata.get("order_id", "")) != str(order.id)
        or transaction_amount != int(order.total)
    ):
        flash("Les informations de paiement ne correspondent pas à la commande.", "danger")
        return redirect(url_for("orders.my_orders"))

    status = str(transaction.get("status", "")).lower()
    if status == "approved" and order.status == "paiement_en_attente":
        # Le statut empêche un rappel répété de déduire le stock une seconde fois.
        order_items = order.items
        products = [(item, db.session.get(Product, item.product_id)) for item in order_items]
        if any(product is None or product.stock < item.quantity for item, product in products):
            order.status = "paiement_a_verifier"
            db.session.commit()
            flash(
                "Paiement confirmé, mais le stock doit être vérifié par notre équipe.",
                "warning",
            )
            return redirect(url_for("orders.my_orders"))
        try:
            for item, product in products:
                product.stock -= item.quantity
                db.session.add(
                    StockMovement(
                        product=product,
                        change=-item.quantity,
                        reason=f"Commande #{order.id}",
                    )
                )
            order.status = "payee"
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            flash(
                "Paiement confirmé, mais la commande nécessite une vérification.",
                "warning",
            )
            return redirect(url_for("orders.my_orders"))
        flash("Paiement confirmé, merci pour votre commande !", "success")
    elif status in {"canceled", "declined"} and order.status == "paiement_en_attente":
        order.status = "paiement_echoue"
        db.session.commit()
        flash("Le paiement a été annulé ou refusé.", "warning")
    elif status == "approved":
        flash("Ce paiement a déjà été pris en compte.", "info")
    else:
        flash("Le paiement est toujours en attente de confirmation.", "info")
    return redirect(url_for("orders.my_orders"))


@orders_bp.route("/orders")
@login_required
def my_orders():
    if current_user.role == ROLE_CLIENT:
        orders = Order.query.filter_by(user_id=current_user.id).all()
    else:
        orders = Order.query.all()
    return render_template("order.html", orders=orders)
