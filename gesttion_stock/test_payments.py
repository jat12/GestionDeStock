import os
import tempfile
from unittest.mock import patch


class FakeResponse:
    def __init__(self, data, status_code=200):
        self.data = data
        self.status_code = status_code
        self.ok = 200 <= status_code < 300

    def json(self):
        return self.data


def main():
    with tempfile.TemporaryDirectory(prefix="fedapay_test_") as tmp_dir:
        os.environ["DATABASE_URL"] = "sqlite:///:memory:"
        os.environ["WHATSAPP_DB_PATH"] = os.path.join(tmp_dir, "whatsapp.db")

        from app import create_app
        from extensions import db
        from models import Order, Product, ROLE_CLIENT, StockMovement, User

        app = create_app()
        app.config.update(
            TESTING=True,
            SECRET_KEY="payment-test",
            FEDAPAY_SECRET_KEY="sandbox-secret",
            FEDAPAY_ENVIRONMENT="sandbox",
        )
        with app.app_context():
            db.create_all()
            user = User(name="Client Test", email="client@test.local", role=ROLE_CLIENT)
            user.set_password("password123")
            product = Product(sku="PAY-1", name="Produit test", price=1500, stock=2)
            db.session.add_all([user, product])
            db.session.commit()
            user_id = user.id
            product_id = product.id

        client = app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = str(user_id)
            session["_fresh"] = True
            session["csrf_token"] = "payment-csrf"
            session["cart"] = {str(product_id): 1}

        with patch(
            "orders.payment.requests.request",
            side_effect=[
                FakeResponse({"v1/transaction": {"id": 9001}}, status_code=201),
                FakeResponse({"v1/token": {"url": "https://sandbox.fedapay.com/pay/test"}}),
            ],
        ) as api_request:
            response = client.post(
                "/checkout",
                data={"csrf_token": "payment-csrf"},
            )
        assert response.status_code == 302
        assert response.headers["Location"] == "https://sandbox.fedapay.com/pay/test"
        transaction_payload = api_request.call_args_list[0].kwargs["json"]
        assert transaction_payload["amount"] == 1500
        assert transaction_payload["currency"] == {"iso": "XOF"}

        with app.app_context():
            order = Order.query.one()
            order_id = order.id
            assert order.status == "paiement_en_attente"
            assert db.session.get(Product, product_id).stock == 2
            assert StockMovement.query.count() == 0

        approved_transaction = {
            "v1/transaction": {
                "id": 9001,
                "status": "approved",
                "amount": 1500,
                "custom_metadata": {"order_id": order_id},
            }
        }
        with patch(
            "orders.payment.requests.request",
            return_value=FakeResponse(approved_transaction),
        ):
            response = client.get(f"/payment/callback/{order_id}?id=9001")
        assert response.status_code == 302

        with app.app_context():
            order = db.session.get(Order, order_id)
            assert order.status == "payee"
            assert db.session.get(Product, product_id).stock == 1
            assert StockMovement.query.count() == 1

        with patch(
            "orders.payment.requests.request",
            return_value=FakeResponse(approved_transaction),
        ):
            client.get(f"/payment/callback/{order_id}?id=9001")
        with app.app_context():
            assert db.session.get(Product, product_id).stock == 1
            assert StockMovement.query.count() == 1

    print("TESTS_PAYMENTS_OK")


if __name__ == "__main__":
    main()
