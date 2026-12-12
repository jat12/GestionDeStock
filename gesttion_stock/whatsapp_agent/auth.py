from functools import wraps

from flask import flash, redirect, url_for
from flask_login import current_user

from models import ROLE_ADMIN, ROLE_VENDEUR


def sav_access_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login", next=url_for("whatsapp_agent.dashboard")))
        # Le tableau SAV et les conversations sont réservés au personnel.
        if current_user.role not in {ROLE_ADMIN, ROLE_VENDEUR}:
            flash("Accès réservé au personnel SAV", "danger")
            return redirect(url_for("index"))
        return view(*args, **kwargs)

    return wrapped
