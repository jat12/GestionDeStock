from datetime import datetime, timedelta, timezone

from flask import render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import (
    Order,
    OrderItem,
    Product,
    ROLE_ADMIN,
    ROLE_CLIENT,
    ROLE_VENDEUR,
    User,
)
from . import admin_bp


def is_admin():
    return current_user.is_authenticated and current_user.role == ROLE_ADMIN


def _summarize_period(title, start, end):
    filters = (
        Order.status == "payee",
        Order.created_at >= start,
        Order.created_at <= end,
    )
    revenue = (
        db.session.query(func.coalesce(func.sum(Order.total), 0))
        .filter(*filters)
        .scalar()
    )
    order_count = Order.query.filter(*filters).count()
    units_sold = (
        db.session.query(func.coalesce(func.sum(OrderItem.quantity), 0))
        .join(Order, Order.id == OrderItem.order_id)
        .filter(*filters)
        .scalar()
    )
    top_products = (
        db.session.query(
            Product.sku,
            Product.name,
            func.sum(OrderItem.quantity).label("quantity"),
            func.sum(OrderItem.quantity * OrderItem.unit_price).label("revenue"),
        )
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(*filters)
        .group_by(Product.id, Product.sku, Product.name)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(5)
        .all()
    )
    return {
        "title": title,
        "start": start,
        "end": end,
        "revenue": float(revenue or 0),
        "order_count": order_count,
        "units_sold": int(units_sold or 0),
        "top_products": top_products,
    }


@admin_bp.route("/admin/users")
@login_required
def list_users():
    if not is_admin():
        flash("Accès refusé", "danger")
        return redirect(url_for("index"))
    users = User.query.all()
    return render_template("users.html", users=users)


@admin_bp.route("/admin/reports")
@login_required
def reports():
    if not is_admin():
        flash("Accès refusé", "danger")
        return redirect(url_for("index"))

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    week_start = datetime.combine(
        now.date() - timedelta(days=now.weekday()),
        datetime.min.time(),
    )
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    year_start = now.replace(
        month=1,
        day=1,
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )
    reports = [
        _summarize_period("Semaine en cours", week_start, now),
        _summarize_period("Mois en cours", month_start, now),
        _summarize_period("Année en cours", year_start, now),
    ]
    return render_template("reports.html", reports=reports)


@admin_bp.route("/admin/users/<int:uid>/promote/<role>", methods=["POST"])
@login_required
def promote_user(uid, role):
    if not is_admin():
        flash("Accès refusé", "danger")
        return redirect(url_for("index"))
    u = User.query.get_or_404(uid)
    if role in [ROLE_CLIENT, ROLE_VENDEUR, ROLE_ADMIN]:
        if u.id == current_user.id and u.role == ROLE_ADMIN and role != ROLE_ADMIN:
            admin_count = User.query.filter_by(role=ROLE_ADMIN).count()
            if admin_count <= 1:
                flash("Impossible de retirer le dernier administrateur", "danger")
                return redirect(url_for("admin.list_users"))
        u.role = role
        db.session.commit()
        flash(f"Rôle de {u.name} changé en {role}", "success")
    return redirect(url_for("admin.list_users"))


@admin_bp.route("/admin/users/<int:uid>/delete", methods=["POST"])
@login_required
def delete_user(uid):
    if not is_admin():
        flash("Accès refusé", "danger")
        return redirect(url_for("index"))
    u = User.query.get_or_404(uid)
    if u.id == current_user.id:
        flash("Vous ne pouvez pas supprimer votre propre compte", "danger")
        return redirect(url_for("admin.list_users"))
    if u.role == ROLE_ADMIN:
        # Évite de supprimer le dernier compte capable de gérer les utilisateurs.
        admin_count = User.query.filter_by(role=ROLE_ADMIN).count()
        if admin_count <= 1:
            flash("Impossible de supprimer le dernier administrateur", "danger")
            return redirect(url_for("admin.list_users"))
    try:
        db.session.delete(u)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Cet utilisateur possède des données liées et ne peut pas être supprimé", "danger")
        return redirect(url_for("admin.list_users"))
    flash("Utilisateur supprimé", "info")
    return redirect(url_for("admin.list_users"))
