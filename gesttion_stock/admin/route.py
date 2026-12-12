from flask import render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError
from extensions import db
from models import User, ROLE_ADMIN, ROLE_CLIENT, ROLE_VENDEUR
from . import admin_bp


def is_admin():
    return current_user.is_authenticated and current_user.role == ROLE_ADMIN


@admin_bp.route("/admin/users")
@login_required
def list_users():
    if not is_admin():
        flash("Accès refusé", "danger")
        return redirect(url_for("index"))
    users = User.query.all()
    return render_template("users.html", users=users)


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
