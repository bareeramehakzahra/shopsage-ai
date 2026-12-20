import pytest
from app import create_app
from config.settings import Config
from database.db import get_connection


@pytest.fixture()
def app_instance(tmp_path, monkeypatch):
    test_db = tmp_path / "test_shopsage.db"
    monkeypatch.setattr(Config, "DATABASE_PATH", test_db)
    app = create_app()
    app.config["TESTING"] = True

    with get_connection() as conn:
        c1 = conn.execute(
            """
            INSERT INTO products (title, brand, category, description, price, currency, image, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "TestBook Air 14",
                "Dell",
                "Ultrabook",
                "Lightweight ultrabook for daily study and coding.",
                600.0,
                "EUR",
                "/static/images/ultrabook.jpg",
                "test_seed",
            ),
        ).lastrowid
        conn.execute(
            "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
            (c1, "CPU", "Intel Core i5 8250U"),
        )
        conn.execute(
            "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
            (c1, "RAM", "8GB"),
        )
        conn.execute(
            "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
            (c1, "Storage", "256GB SSD"),
        )

        c2 = conn.execute(
            """
            INSERT INTO products (title, brand, category, description, price, currency, image, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "ProGamer X15",
                "Asus",
                "Ultrabook",
                "High-performance laptop with discrete graphics.",
                1200.0,
                "EUR",
                "/static/images/ultrabook.jpg",
                "test_seed",
            ),
        ).lastrowid

        c3 = conn.execute(
            """
            INSERT INTO products (title, brand, category, description, price, currency, image, source, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "Archived Laptop",
                "HP",
                "Notebook",
                "Inactive listing.",
                450.0,
                "EUR",
                "/static/images/notebook.jpg",
                "test_seed",
                0,
            ),
        ).lastrowid
        conn.commit()

    app.config["TEST_PRODUCT_IDS"] = {"cheap": c1, "expensive": c2, "inactive": c3}
    return app


@pytest.fixture()
def client(app_instance):
    return app_instance.test_client()


def test_product_detail_page_renders_specs_and_cart_controls(app_instance, client):
    ids = app_instance.config["TEST_PRODUCT_IDS"]
    res = client.get(f"/product/{ids['cheap']}")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "TestBook Air 14" in html
    assert "Lightweight ultrabook for daily study and coding." in html
    assert "Intel Core i5 8250U" in html
    assert "Add to Cart" in html
    assert "Buy Now" in html
    assert "ProGamer X15" in html

    missing = client.get("/product/999999")
    assert missing.status_code == 404

    inactive = client.get(f"/product/{ids['inactive']}")
    assert inactive.status_code == 404


def test_cart_api_lifecycle_and_shipping_threshold(app_instance, client):
    ids = app_instance.config["TEST_PRODUCT_IDS"]

    empty = client.get("/api/cart")
    assert empty.status_code == 200
    assert empty.get_json()["item_count"] == 0

    bad_qty = client.post("/api/cart/items", json={"product_id": ids["cheap"], "quantity": 0})
    assert bad_qty.status_code == 400

    inactive_res = client.post("/api/cart/items", json={"product_id": ids["inactive"], "quantity": 1})
    assert inactive_res.status_code == 404

    # Under 1000 EUR -> 25 EUR shipping
    added = client.post("/api/cart/items", json={"product_id": ids["cheap"], "quantity": 1})
    assert added.status_code == 201
    data = added.get_json()
    assert data["item_count"] == 1
    assert data["subtotal"] == 600.0
    assert data["shipping_cost"] == 25.0
    assert data["total_amount"] == 625.0

    # Increment to 2 -> 1200 EUR -> free shipping
    updated = client.patch(f"/api/cart/items/{ids['cheap']}", json={"quantity": 2})
    assert updated.status_code == 200
    data = updated.get_json()
    assert data["item_count"] == 2
    assert data["subtotal"] == 1200.0
    assert data["shipping_cost"] == 0.0
    assert data["total_amount"] == 1200.0

    # Setting quantity to 0 removes item
    removed_via_patch = client.patch(f"/api/cart/items/{ids['cheap']}", json={"quantity": 0})
    assert removed_via_patch.status_code == 200
    assert removed_via_patch.get_json()["item_count"] == 0

    # Add two products, delete one, clear the rest
    client.post("/api/cart/items", json={"product_id": ids["cheap"], "quantity": 1})
    client.post("/api/cart/items", json={"product_id": ids["expensive"], "quantity": 1})
    deleted = client.delete(f"/api/cart/items/{ids['cheap']}")
    assert deleted.status_code == 200
    assert deleted.get_json()["item_count"] == 1

    cleared = client.delete("/api/cart")
    assert cleared.status_code == 200
    assert cleared.get_json()["item_count"] == 0


def test_checkout_api_validation_and_order_creation(app_instance, client):
    ids = app_instance.config["TEST_PRODUCT_IDS"]

    # Cannot checkout with empty cart
    empty_checkout = client.post(
        "/api/checkout",
        json={
            "customer_name": "Ali Raza",
            "customer_email": "ali@example.com",
            "shipping_address": "12 Clifton Road",
            "city": "Karachi",
            "payment_method": "cash_on_delivery",
        },
    )
    assert empty_checkout.status_code == 400

    client.post("/api/cart/items", json={"product_id": ids["expensive"], "quantity": 1})

    # Invalid email rejected
    bad_email = client.post(
        "/api/checkout",
        json={
            "customer_name": "Ali Raza",
            "customer_email": "not-an-email",
            "shipping_address": "12 Clifton Road",
            "city": "Karachi",
            "payment_method": "cash_on_delivery",
        },
    )
    assert bad_email.status_code == 400

    # Valid checkout creates order and clears cart
    ok = client.post(
        "/api/checkout",
        json={
            "customer_name": "Ali Raza",
            "customer_email": "ali@example.com",
            "customer_phone": "+923001234567",
            "shipping_address": "12 Clifton Road",
            "city": "Karachi",
            "postal_code": "75500",
            "country": "Pakistan",
            "payment_method": "demo_card",
            "order_notes": "Call on arrival",
        },
    )
    assert ok.status_code == 201
    order = ok.get_json()["order"]
    assert order["order_number"].startswith("SS-")
    assert order["total_amount"] == 1200.0
    assert order["status"] == "confirmed"
    assert len(order["items"]) == 1

    # Cart is now empty
    assert client.get("/api/cart").get_json()["item_count"] == 0

    # Order confirmation page and API work for same session
    receipt_page = client.get(f"/order/{order['order_number']}")
    assert receipt_page.status_code == 200
    assert order["order_number"] in receipt_page.get_data(as_text=True)

    # Another browser session cannot see this order or cart
    other_client = app_instance.test_client()
    assert other_client.get(f"/api/orders/{order['order_number']}").status_code == 404
    assert other_client.get(f"/order/{order['order_number']}").status_code == 404


def test_html_cart_checkout_and_orders_flow(app_instance, client):
    ids = app_instance.config["TEST_PRODUCT_IDS"]
    client.post("/api/cart/items", json={"product_id": ids["cheap"], "quantity": 1})

    cart_page = client.get("/cart")
    assert cart_page.status_code == 200
    assert "TestBook Air 14" in cart_page.get_data(as_text=True)

    checkout_get = client.get("/checkout")
    assert checkout_get.status_code == 200
    assert "Simulated Academic Checkout" in checkout_get.get_data(as_text=True)

    checkout_post = client.post(
        "/checkout",
        data={
            "customer_name": "Sara Ahmed",
            "customer_email": "sara@example.com",
            "shipping_address": "45 Gulberg III",
            "city": "Lahore",
            "country": "Pakistan",
            "payment_method": "bank_transfer",
        },
        follow_redirects=True,
    )
    assert checkout_post.status_code == 200
    body = checkout_post.get_data(as_text=True)
    assert "Demo order confirmed" in body
    assert "TestBook Air 14" in body

    orders_page = client.get("/orders")
    assert orders_page.status_code == 200
    assert "Lahore, Pakistan" in orders_page.get_data(as_text=True)
