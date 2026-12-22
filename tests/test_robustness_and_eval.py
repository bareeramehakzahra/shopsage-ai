import pandas as pd
import pytest
from app import create_app
from app.services.recommendation_service import invalidate_recommender_cache
from config.settings import Config
from database.db import get_connection
from ml.evaluation.test_eval import CSV_PATH, evaluate_recommender
from ml.preprocessing.prepare_data import clean_products_dataframe, clean_reviews_dataframe


@pytest.fixture()
def app_instance(tmp_path, monkeypatch):
    invalidate_recommender_cache()
    test_db = tmp_path / "test_robustness.db"
    monkeypatch.setattr(Config, "DATABASE_PATH", test_db)
    monkeypatch.setattr(Config, "ADMIN_USERNAME", "admin")
    monkeypatch.setattr(Config, "ADMIN_PASSWORD", "testpass123")
    app = create_app()
    app.config["TESTING"] = True

    with get_connection() as conn:
        ids = []
        for idx, (title, brand, cat, price, cpu, ram) in enumerate([
            ("Alpha Book 14", "Dell", "Ultrabook", 900.0, "Intel Core i5", "8GB"),
            ("Beta Gamer 15", "Asus", "Gaming", 1400.0, "Intel Core i7", "16GB"),
            ("Gamma Note 13", "Lenovo", "Notebook", 600.0, "Intel Core i3", ""),
        ], start=1):
            pid = conn.execute(
                """
                INSERT INTO products (title, brand, category, description, price, currency, image, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (title, brand, cat, f"{title} laptop", price, "EUR", "/static/images/notebook.jpg", "seed"),
            ).lastrowid
            conn.execute(
                "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
                (pid, "Product Code", f"LAP-R-{idx}"),
            )
            conn.execute(
                "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
                (pid, "CPU", cpu),
            )
            if ram:
                conn.execute(
                    "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
                    (pid, "RAM", ram),
                )
            ids.append(pid)
        conn.commit()

    app.config["ROBUST_IDS"] = ids
    yield app
    invalidate_recommender_cache()


@pytest.fixture()
def client(app_instance):
    return app_instance.test_client()


def test_compare_api_three_products_and_missing_attributes(app_instance, client):
    p1, p2, p3 = app_instance.config["ROBUST_IDS"]

    assert client.get("/api/products/compare").status_code == 400
    assert client.get(f"/api/products/compare?ids={p1}").status_code == 400
    assert client.get("/api/products/compare?ids=9991,9992").status_code == 404

    res = client.get(f"/api/products/compare?ids={p1},{p2},{p3}")
    assert res.status_code == 200
    data = res.get_json()
    assert len(data["products"]) == 3
    # Gamma Note 13 has no RAM attribute -> returned as None (never invented)
    assert data["specifications"]["RAM"][str(p3)] is None

    html_res = client.get(f"/comparison?ids={p1},{p2},{p3}")
    assert html_res.status_code == 200
    assert "Not available" in html_res.get_data(as_text=True)


def test_recommendations_api_validation_compare_and_noisy_queries(client):
    assert client.get("/api/recommendations").status_code == 400
    assert client.get("/api/recommendations?q=dell&method=unknown").status_code == 400
    assert client.get("/api/recommendations?q=dell&top_k=50").status_code == 400

    comp = client.get("/api/recommendations?q=gaming+laptop&compare=true&top_k=2")
    assert comp.status_code == 200
    comp_json = comp.get_json()
    assert "baseline" in comp_json and "tfidf" in comp_json

    noisy = client.post("/api/recommendations", json={"query": "zxqvbnm credit card payment"})
    assert noisy.status_code == 200
    noisy_json = noisy.get_json()
    assert noisy_json["results"] == []
    assert len(noisy_json["fallback_options"]) >= 1


def test_admin_csv_import_validation_duplicates_and_quality(client):
    assert client.post("/api/admin/import", json={"csv_text": "title,category,price\n"}).status_code == 401

    login = client.post("/api/admin/login", json={"username": "admin", "password": "testpass123"})
    assert login.status_code == 200

    csv_payload = "\n".join([
        "product_id,title,brand,category,price,ram,cpu",
        "LAP-NEW-1,Fresh Ultrabook,HP,Ultrabook,950,8GB,Intel Core i5",
        "LAP-R-1,Alpha Book 14,Dell,Ultrabook,900,8GB,Intel Core i5",  # duplicate Product Code
        "LAP-BAD-0,,Acer,Notebook,400,4GB,Intel Celeron",               # missing title
        "LAP-BAD-1,No Category Laptop,Acer,,500,4GB,Intel Core i3",    # missing category
        "LAP-BAD-2,Negative Price,Acer,Notebook,-100,4GB,Intel Core i3", # negative price
    ])

    imp = client.post("/api/admin/import", json={"filename": "batch.csv", "csv_text": csv_payload})
    assert imp.status_code == 200
    report = imp.get_json()
    assert report["imported_count"] == 1
    assert report["duplicate_count"] == 1
    assert report["rejected_count"] == 4
    reasons = [r["reason"] for r in report["rejected_rows"]]
    assert any("Duplicate" in r for r in reasons)
    assert any("Negative" in r or "negative" in r for r in reasons)

    quality = client.get("/api/admin/quality").get_json()
    assert quality["total_products"] == 4
    assert len(quality["import_history"]) == 1

    logs = client.get("/api/admin/logs").get_json()
    assert any("batch.csv" in item["action"] for item in logs["items"])


def test_preprocessing_cleaning_and_eval_metrics():
    raw_products = pd.DataFrame([
        {"product_id": "P1", "title": "  Dell XPS  ", "brand": "Dell", "category": "ultrabook", "price": "1200"},
        {"product_id": "P1", "title": "Dell XPS", "brand": "Dell", "category": "ultrabook", "price": "1200"},
        {"product_id": "P2", "title": "", "brand": "HP", "category": "notebook", "price": "500"},
        {"product_id": "P3", "title": "Bad Price", "brand": "HP", "category": "notebook", "price": "-5"},
    ])
    clean_p, p_rep = clean_products_dataframe(raw_products)
    assert p_rep["clean_rows"] == 1
    assert clean_p.iloc[0]["category"] == "Ultrabook"

    raw_reviews = pd.DataFrame([
        {"product_id": "P1", "review_text": "Great screen", "rating": "5", "source": "s"},
        {"product_id": "P1", "review_text": "  great screen  ", "rating": "5", "source": "s"},
        {"product_id": "P1", "review_text": "Bad battery", "rating": "1", "source": "s"},
        {"product_id": "P1", "review_text": "Invalid rating", "rating": "9", "source": "s"},
    ])
    clean_r, r_rep = clean_reviews_dataframe(raw_reviews)
    assert r_rep["clean_rows"] == 2
    assert set(clean_r["sentiment"]) == {"positive", "negative"}

    eval_out = evaluate_recommender(CSV_PATH, save_json=False)
    assert eval_out["benchmark_queries"] == 10
    assert eval_out["methods"]["tfidf"]["ndcg_at_5"] > eval_out["methods"]["baseline"]["ndcg_at_5"]
    assert eval_out["methods"]["tfidf"]["precision_at_5"] > eval_out["methods"]["baseline"]["precision_at_5"]


def test_fresh_database_auto_seeds_on_startup(tmp_path, monkeypatch):
    invalidate_recommender_cache()
    fresh_db = tmp_path / "fresh_pc.db"
    monkeypatch.setattr(Config, "DATABASE_PATH", fresh_db)

    app = create_app(auto_seed=True)
    app.config["TESTING"] = True
    client = app.test_client()

    products_res = client.get("/api/products").get_json()
    assert products_res["total"] == 100

    reviews_res = client.get("/api/reviews/summary").get_json()
    assert reviews_res["review_count"] == 108

    rec_res = client.get("/api/recommendations?q=gaming+laptop").get_json()
    assert len(rec_res["results"]) >= 1

    # Calling auto-seed again should not duplicate anything
    from app import ensure_initial_data
    ensure_initial_data()
    assert client.get("/api/products").get_json()["total"] == 100
    assert client.get("/api/reviews/summary").get_json()["review_count"] == 108
    invalidate_recommender_cache()
