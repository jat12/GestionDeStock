from flask import flash, redirect, render_template, request, url_for
from flask_login import login_required, login_user, logout_user

from extensions import db
from models import ROLE_CLIENT, User

from . import auth_bp


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form["password"]
        if not email or not password:
            flash("Email et mot de passe requis", "danger")
            return render_template("login.html")
        user = User.query.filter_by(email=email).first()
        # Bloque encore l'ancien identifiant par défaut si la base n'a pas été migrée.
        if user and user.check_password(password) and password != "admin":
            login_user(user)
            flash("Connexion réussie", "success")
            return redirect(url_for("index"))
        if user and password == "admin" and user.check_password(password):
            flash(
                "Le mot de passe administrateur par défaut est désactivé. "
                "Configurez ADMIN_PASSWORD puis relancez init-db.",
                "danger",
            )
            return render_template("login.html")
        flash("Identifiants invalides", "danger")
    return render_template("login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if len(name) < 2 or len(name) > 120:
            flash("Le nom doit contenir entre 2 et 120 caractères", "danger")
        elif len(email) > 255 or "@" not in email:
            flash("Adresse email invalide", "danger")
        elif len(password) < 8:
            flash("Le mot de passe doit contenir au moins 8 caractères", "danger")
        else:
            if User.query.filter_by(email=email).first():
                flash("Email déjà utilisé", "danger")
            else:
                user = User(name=name, email=email, role=ROLE_CLIENT)
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                flash("Compte créé, connectez-vous", "success")
                return redirect(url_for("auth.login"))
    return render_template("register.html")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Déconnecté", "info")
    return redirect(url_for("auth.login"))
