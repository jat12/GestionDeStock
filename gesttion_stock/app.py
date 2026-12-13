import secrets

from flask import Flask, abort, current_app, jsonify, render_template, request, session
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.middleware.proxy_fix import ProxyFix

from admin import admin_bp
from api import mobile_api_bp
from auth import auth_bp
from commands import init_db
from config import Config, MAX_PRODUCT_IMAGE_BYTES
from extensions import db, login_manager
from models import User
from orders import orders_bp
from product import products_bp
from whatsapp_agent import whatsapp_bp
from whatsapp_agent.cli import whatsapp_demo, whatsapp_reset
from whatsapp_agent.database import init_app as init_whatsapp_storage


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    if app.config["PROXY_FIX_ENABLED"]:
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=1,
            x_proto=1,
            x_host=1,
        )

    @app.before_request
    def protect_mutating_requests():
        if request.endpoint == "products.add_product" and request.method == "POST":
            request.max_content_length = MAX_PRODUCT_IMAGE_BYTES + 65536
        if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
            return None
        # Meta ne fournit pas de session CSRF ; la route webhook valide sa signature HMAC.
        if request.path == "/whatsapp/webhook" or request.path.startswith("/api/v1/"):
            return None
        session_token = session.get("csrf_token")
        supplied_token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not session_token or not supplied_token or not secrets.compare_digest(session_token, supplied_token):
            abort(400, "Jeton CSRF invalide ou absent")

    @app.context_processor
    def inject_csrf_token():
        token = session.get("csrf_token")
        if not token:
            # Le même jeton est partagé par les formulaires rendus pendant cette session.
            token = secrets.token_hex(32)
            session["csrf_token"] = token
        return {"csrf_token": token}

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    init_whatsapp_storage(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(whatsapp_bp)
    app.register_blueprint(mobile_api_bp)

    app.cli.add_command(init_db)
    app.cli.add_command(whatsapp_demo)
    app.cli.add_command(whatsapp_reset)

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.get("/health")
    def health():
        try:
            db.session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            current_app.logger.exception("Database health check failed")
            return jsonify({"status": "unavailable"}), 503
        return jsonify({"status": "ok"}), 200

    return app


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


app = create_app()
