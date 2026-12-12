from flask import Blueprint

admin_bp = Blueprint("admin", __name__, template_folder="templates")

from . import route  # noqa: E402,F401
