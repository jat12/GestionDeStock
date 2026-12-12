from flask import Blueprint

whatsapp_bp = Blueprint(
    "whatsapp_agent",
    __name__,
    template_folder="templates",
    url_prefix="/whatsapp",
)

from . import routes  # noqa: E402,F401
