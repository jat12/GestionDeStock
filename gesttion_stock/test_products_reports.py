import base64
import os
import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from io import BytesIO

from sqlalchemy import inspect, text

TEST_DIR = tempfile.mkdtemp(prefix="stock_products_")
os.environ["APP_ENV"] = "development"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DIR}/stock.db"
os.environ["WHATSAPP_DB_PATH"] = os.path.join(TEST_DIR, "whatsapp.db")
os.environ["ADMIN_EMAIL"] = "admin@example.test"
os.environ["ADMIN_PASSWORD"] = "secure-test-admin-password"

from config import MAX_PRODUCT_IMAGE_BYTES  # noqa: E402
from app import create_app  # noqa: E402
from extensions import db  # noqa: E402
from models import Order, OrderItem, Product, ROLE_ADMIN, ROLE_VENDEUR, User  # noqa: E402


PNG_DATA = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADUlEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC"
)


def authenticate(client, user_id):
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True
        session["csrf_token"] = "test-csrf-token"


def main():
    app = create_app()
    app.config["TESTING"] = True

    try:
        with app.app_context():
            with db.engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        CREATE TABLE products (
                            id INTEGER PRIMARY KEY,
                            sku VARCHAR(80) NOT NULL UNIQUE,
                            name VARCHAR(200) NOT NULL,
                            price FLOAT NOT NULL,
                            stock INTEGER NOT NULL,
                            created_at DATETIME
                        )
                        """
                    )
                )
                connection.execute(
                    text(
                        """
                        INSERT INTO products (sku, name, price, stock)
                        VALUES ('OLD-1', 'Produit existant', 1000, 3)
                        """
                    )
                )

        result = app.test_cli_runner().invoke(args=["init-db"])
        assert result.exit_code == 0, result.output

        with app.app_context():
            columns = {
                column["name"] for column in inspect(db.engine).get_columns("products")
            }
            assert {"image_data", "image_mimetype"} <= columns
            existing_product = Product.query.filter_by(sku="OLD-1").one()
            assert existing_product.stock == 3
            admin = User.query.filter_by(role=ROLE_ADMIN).one()
            vendor = User(name="Vendeur", email="vendor@example.test", role=ROLE_VENDEUR)
            vendor.set_password("test-password")
            db.session.add(vendor)
            db.session.commit()
            admin_id = admin.id
            vendor_id = vendor.id

        admin_client = app.test_client()
        authenticate(admin_client, admin_id)
        response = admin_client.post(
            "/products/add",
            data={
                "csrf_token": "test-csrf-token",
                "sku": "IMG-1",
                "name": "Produit illustré",
                "price": "1150",
                "stock": "4",
                "image": (BytesIO(PNG_DATA), "produit.png"),
            },
            follow_redirects=True,
        )
        assert response.status_code == 200
        assert "Produit illustré" in response.get_data(as_text=True)

        with app.app_context():
            product = Product.query.filter_by(sku="IMG-1").one()
            product_id = product.id
            assert product.image_mimetype == "image/png"
            assert product.image_data == PNG_DATA
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            db.session.add(
                Order(
                    user_id=admin_id,
                    status="payee",
                    total=2300,
                    created_at=now - timedelta(minutes=1),
                    items=[
                        OrderItem(
                            product_id=product_id,
                            quantity=2,
                            unit_price=1150,
                        )
                    ],
                )
            )
            db.session.add(
                Order(
                    user_id=admin_id,
                    status="paiement_en_attente",
                    total=9999,
                    created_at=now,
                    items=[
                        OrderItem(
                            product_id=product_id,
                            quantity=99,
                            unit_price=101,
                        )
                    ],
                )
            )
            db.session.commit()

        public_client = app.test_client()
        response = public_client.get("/")
        public_home_html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "La carte" in public_home_html
        assert "Produit illustré" in public_home_html
        assert "Se connecter pour commander" in public_home_html

        response = public_client.get("/products")
        assert response.status_code == 200
        assert "Produit illustré" in response.get_data(as_text=True)

        response = public_client.get(f"/products/{product_id}/image")
        assert response.status_code == 200
        assert response.mimetype == "image/png"

        with public_client.session_transaction() as public_session:
            public_csrf_token = public_session["csrf_token"]
        response = public_client.post(
            f"/cart/add/{product_id}",
            data={"csrf_token": public_csrf_token},
        )
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]

        response = admin_client.get("/")
        dashboard_html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "Tableau de bord" in dashboard_html
        assert "2 300" in dashboard_html or "2300" in dashboard_html
        assert "Commandes récentes" in dashboard_html
        assert "Articles à la carte" in dashboard_html

        response = admin_client.get(f"/products/{product_id}/image")
        assert response.status_code == 200
        assert response.mimetype == "image/png"
        assert response.data == PNG_DATA

        response = admin_client.get("/admin/reports")
        report_html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "Semaine en cours" in report_html
        assert "Mois en cours" in report_html
        assert "Année en cours" in report_html
        assert "2300 FCFA" in report_html
        assert "Commandes payées : 1" in report_html
        assert "Unités vendues : 2" in report_html

        vendor_client = app.test_client()
        authenticate(vendor_client, vendor_id)
        response = vendor_client.get("/admin/reports")
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/")

        invalid_image_client = app.test_client()
        authenticate(invalid_image_client, admin_id)
        response = invalid_image_client.post(
            "/products/add",
            data={
                "csrf_token": "test-csrf-token",
                "sku": "BAD-IMG",
                "name": "Fichier invalide",
                "price": "10",
                "stock": "1",
                "image": (BytesIO(b"<svg></svg>"), "image.svg"),
            },
        )
        assert response.status_code == 200
        assert "Format d’image invalide" in response.get_data(as_text=True)
        with app.app_context():
            assert Product.query.filter_by(sku="BAD-IMG").first() is None

        oversized_client = app.test_client()
        authenticate(oversized_client, admin_id)
        response = oversized_client.post(
            "/products/add",
            data={
                "csrf_token": "test-csrf-token",
                "sku": "LARGE-IMG",
                "name": "Image trop volumineuse",
                "price": "10",
                "stock": "1",
                "image": (
                    BytesIO(
                        b"\x89PNG\r\n\x1a\n"
                        + b"x" * (MAX_PRODUCT_IMAGE_BYTES + 65536)
                    ),
                    "large.png",
                ),
            },
        )
        assert response.status_code == 413
        with app.app_context():
            assert Product.query.filter_by(sku="LARGE-IMG").first() is None

        print("TESTS_PRODUCTS_REPORTS_OK")
    finally:
        with app.app_context():
            db.session.remove()
            db.engine.dispose()
        shutil.rmtree(TEST_DIR, ignore_errors=True)


if __name__ == "__main__":
    main()
