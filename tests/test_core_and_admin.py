import pytest
from app import create_app
from app.services.recommendation_service import invalidate_recommender_cache
from config.settings import Config
from database.db import get_connection


@pytest.fixture()
def app_instance(tmp_path, monkeypatch):
    invalidate_recommender_cache()
    test_db = tmp_path / "test_core_shopsage.db"
    monkeypatch.setattr(Config, "DATABASE_PATH", test_db)
    monkeypatch.setattr(Config, "ADMIN_USERNAME", "admin")
    monkeypatch.setattr(Config, "ADMIN_PASSWORD", "testpass123")
    app = create_app()
    app.config["TESTING"] = True

    with get_connection() as conn:
        p1 = conn.execute(
            """
            INSERT INTO products (title, brand, category, description, price, currency, image, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "Dell Student 14",
                "Dell",
                "Notebook",
                "Reliable student notebook for coding and coursework.",
                550.0,
                "EUR",
                "/static/images/notebook.jpg",
                "test_seed",
            ),
        ).lastrowid
        conn.execute(
            "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
            (p1, "Product Code", "LAP-TEST-1"),
        )
        conn.execute(
            "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
            (p1, "RAM", "8GB"),
        )
        conn.execute(
            "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
            (p1, "CPU", "Intel Core i5 8250U"),
        )

        p2 = conn.execute(
            """
            INSERT INTO products (title, brand, category, description, price, currency, image, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "Lenovo Creator 16",
                "Lenovo",
                "Gaming",
                "High performance gaming and student creative laptop.",
                1300.0,
                "EUR",
                "/static/images/gaming.jpg",
                "test_seed",
            ),
        ).lastrowid
        conn.execute(
            "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
            (p2, "Product Code", "LAP-TEST-2"),
        )
        conn.execute(
            "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
            (p2, "RAM", "16GB"),
        )
        conn.execute(
            "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
            (p2, "CPU", "Intel Core i7 8750H"),
        )
        conn.commit()

    app.config["TEST_IDS"] = {"p1": p1, "p2": p2}
    yield app
    invalidate_recommender_cache()


@pytest.fixture()
def client(app_instance):
    return app_instance.test_client()


def test_home_page_displays_vertical_and_limitations(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "Laptops" in html
    assert "Decision-support prototype" in html


def test_search_fallback_and_session_preferences_isolation(app_instance, client):
    # Impossible query returns fallback options in HTML
    res = client.get("/search?q=Apple+gaming+laptop+under+100+euros")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "Closest available laptops by price" in html
    assert "Dell Student 14" in html

    # Save RAM=16GB preference and verify search filters out 8GB laptop
    pref_res = client.post(
        "/api/preferences",
        json={"ram": "16GB", "use_case": "Gaming", "target_budget": 1400},
    )
    assert pref_res.status_code == 200

    personalised = client.get("/search")
    assert personalised.status_code == 200
    p_html = personalised.get_data(as_text=True)
    assert "Personalised using your saved session preferences" in p_html
    assert "Lenovo Creator 16" in p_html
    assert "Dell Student 14" not in p_html

    # Another browser session must not see client's preferences
    other = app_instance.test_client()
    other_prefs = other.get("/api/preferences").get_json()["preferences"]
    assert other_prefs == {}


def test_admin_edit_preserves_product_code_and_syncs_recommender(app_instance, client):
    ids = app_instance.config["TEST_IDS"]

    # Unauthenticated admin API rejected
    assert client.get("/api/admin/products").status_code == 401

    login = client.post("/api/admin/login", json={"username": "admin", "password": "testpass123"})
    assert login.status_code == 200

    # Edit p1 and verify Product Code is preserved
    updated = client.put(
        f"/api/admin/products/{ids['p1']}",
        json={
            "title": "Dell Student 14 Updated",
            "brand": "Dell",
            "category": "Notebook",
            "price": 599.0,
            "attributes": {"CPU": "Intel Core i5 10210U", "RAM": "16GB"},
        },
    )
    assert updated.status_code == 200
    upd_json = updated.get_json()
    assert upd_json["title"] == "Dell Student 14 Updated"
    assert upd_json["attributes"]["Product Code"] == "LAP-TEST-1"
    assert upd_json["attributes"]["RAM"] == "16GB"

    # Admin creates a unique new product and recommender sees it immediately
    created = client.post(
        "/api/admin/products",
        json={
            "title": "QuantumBook Zen OLED",
            "brand": "Asus",
            "category": "Ultrabook",
            "price": 1150.0,
            "description": "Ultra-sharp OLED display ultrabook.",
            "attributes": {"CPU": "AMD Ryzen 7", "RAM": "16GB"},
        },
    )
    assert created.status_code == 201
    new_id = created.get_json()["id"]

    rec_after_add = client.get("/api/recommendations?q=QuantumBook+OLED").get_json()
    assert any(item.get("db_id") == new_id for item in rec_after_add["results"])

    # Deactivate and verify recommender drops it immediately
    deact = client.delete(f"/api/admin/products/{new_id}")
    assert deact.status_code == 200
    rec_after_deact = client.get("/api/recommendations?q=QuantumBook+OLED").get_json()
    assert not any(item.get("db_id") == new_id for item in rec_after_deact["results"])

    # Admin catalogue page renders edit modal
    cat_page = client.get("/admin/catalogue")
    assert cat_page.status_code == 200
    assert "edit-product-modal" in cat_page.get_data(as_text=True)
