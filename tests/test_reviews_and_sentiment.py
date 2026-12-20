import csv
import pytest
from app import create_app
from config.settings import Config
from database.db import get_connection
from ml.sentiment.aspect_analyzer import detect_aspects, summarize_aspects
from ml.sentiment.sentiment_model import SentimentModelBundle
from ml.sentiment.train_and_eval import train_from_csv
from scripts.import_reviews_csv import import_reviews_from_csv


@pytest.fixture()
def app_instance(tmp_path, monkeypatch):
    test_db = tmp_path / "test_reviews.db"
    monkeypatch.setattr(Config, "DATABASE_PATH", test_db)
    app = create_app()
    app.config["TESTING"] = True

    with get_connection() as conn:
        p1 = conn.execute(
            """
            INSERT INTO products (title, brand, category, description, price, currency, image, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("TestBook Pro", "Dell", "Ultrabook", "Daily laptop.", 900.0, "EUR", "/static/images/ultrabook.jpg", "test"),
        ).lastrowid
        conn.execute(
            "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
            (p1, "Product Code", "LAP-REV-1"),
        )
        p2 = conn.execute(
            """
            INSERT INTO products (title, brand, category, description, price, currency, image, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("GameRig 15", "Asus", "Gaming", "Gaming laptop.", 1400.0, "EUR", "/static/images/gaming.jpg", "test"),
        ).lastrowid
        conn.execute(
            "INSERT INTO product_attributes (product_id, attribute_name, attribute_value) VALUES (?, ?, ?)",
            (p2, "Product Code", "LAP-REV-2"),
        )
        conn.commit()

    app.config["TEST_PIDS"] = (p1, p2)
    return app


@pytest.fixture()
def client(app_instance):
    return app_instance.test_client()


def test_aspect_detection_and_summary():
    aspects = detect_aspects("Fast processor performance, bright screen display, weak battery drain, sturdy keyboard build.")
    assert set(aspects) == {"performance", "display", "battery", "build_quality"}

    summary = summarize_aspects(
        [
            {"review_text": "Fast smooth CPU speed", "sentiment": "positive", "rating": 5.0, "source": "test"},
            {"review_text": "Responsive multitasking", "sentiment": "positive", "rating": 4.0, "source": "test"},
            {"review_text": "Very fast boot", "sentiment": "positive", "rating": 5.0, "source": "test"},
        ],
        min_evidence=3,
    )
    perf = next(a for a in summary if a["key"] == "performance")
    assert perf["mention_count"] == 3
    assert perf["positive_pct"] == 100
    assert perf["has_sufficient_evidence"] is True


def test_empty_reviews_shows_insufficient_data_without_fake_stats(app_instance, client):
    p1, _ = app_instance.config["TEST_PIDS"]

    api_res = client.get("/api/reviews/summary")
    assert api_res.status_code == 200
    payload = api_res.get_json()
    assert payload["review_count"] == 0
    assert payload["has_sufficient_data"] is False
    assert "No customer reviews are available" in payload["uncertainty_message"]

    page_res = client.get("/reviews")
    assert page_res.status_code == 200
    html = page_res.get_data(as_text=True)
    assert "INSUFFICIENT REVIEW DATA" in html
    assert "78%" not in html

    prod_res = client.get(f"/product/{p1}")
    assert prod_res.status_code == 200
    assert "0 customer reviews available" in prod_res.get_data(as_text=True)


def test_train_import_and_live_review_endpoints(app_instance, client, tmp_path):
    p1, p2 = app_instance.config["TEST_PIDS"]

    sample_rows = [
        ("LAP-REV-1", "Fast smooth laptop performance and bright screen display.", "5", "kaggle_reviews"),
        ("LAP-REV-1", "Great keyboard build quality and snappy speed for work.", "5", "kaggle_reviews"),
        ("LAP-REV-1", "Battery life drains quickly and screen looks dim outdoors.", "1", "kaggle_reviews"),
        ("LAP-REV-1", "Average display and decent battery power for the price.", "3", "kaggle_reviews"),
        ("LAP-REV-2", "Super fast gaming performance and awesome crisp screen.", "5", "kaggle_reviews"),
        ("LAP-REV-2", "Very loud fan noise and heavy plastic build quality.", "2", "kaggle_reviews"),
        ("LAP-REV-2", "Okay speed and average battery backup.", "3", "kaggle_reviews"),
        ("LAP-REV-2", "Terrible laggy CPU and poor battery charger.", "1", "kaggle_reviews"),
        ("LAP-REV-1", "Responsive processor and durable hinge build.", "4", "kaggle_reviews"),
        ("LAP-REV-2", "Smooth graphics and bright IPS display panel.", "5", "kaggle_reviews"),
        ("LAP-REV-1", "Slow boot and disappointing battery life.", "2", "kaggle_reviews"),
        ("LAP-REV-2", "Decent keyboard, neutral overall experience.", "3", "kaggle_reviews"),
    ]

    csv_path = tmp_path / "reviews.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["product_id", "review_text", "rating", "source"])
        writer.writerows(sample_rows)

    artifact = tmp_path / "sentiment_model.joblib"
    metrics = train_from_csv(csv_path, artifact_path=artifact)
    assert "baseline_macro_f1" in metrics
    assert "final_macro_f1" in metrics
    assert len(metrics["confusion_matrix"]) >= 1
    assert artifact.exists()

    loaded = SentimentModelBundle.load(artifact)
    pred = loaded.predict("Fast laptop with great screen display")
    assert pred["sentiment"] in {"positive", "neutral", "negative"}
    assert 0.0 <= pred["confidence"] <= 1.0

    imp = import_reviews_from_csv(csv_path, artifact_path=artifact)
    assert imp["imported"] == 12
    assert imp["rejected"] == 0

    # Product 1 summary has >= 3 reviews
    p1_api = client.get(f"/api/products/{p1}/reviews")
    assert p1_api.status_code == 200
    p1_data = p1_api.get_json()
    assert p1_data["review_count"] == 6
    assert p1_data["has_sufficient_data"] is True
    assert len(p1_data["excerpts"]) >= 1

    # Reviews page displays real data & excerpts
    rev_page = client.get(f"/reviews?product_id={p1}")
    assert rev_page.status_code == 200
    rev_html = rev_page.get_data(as_text=True)
    assert "Reviews analysed: 6" in rev_html
    assert "kaggle_reviews" in rev_html

    # Product page displays live review count
    prod_page = client.get(f"/product/{p1}")
    assert prod_page.status_code == 200
    prod_html = prod_page.get_data(as_text=True)
    assert "Based on <strong>6</strong>" in prod_html
    assert "review(s)" in prod_html

    # Nonexistent product returns 404
    assert client.get("/api/products/999999/reviews").status_code == 404


def test_synthetic_source_shows_disclosure_banner(app_instance, client):
    p1, _ = app_instance.config["TEST_PIDS"]
    with get_connection() as conn:
        rev_id = conn.execute(
            "INSERT INTO reviews (product_id, review_text, rating, source) VALUES (?, ?, ?, ?)",
            (p1, "Great smooth performance and crisp screen display.", 5.0, "synthetic_demo"),
        ).lastrowid
        conn.execute(
            "INSERT INTO review_predictions (review_id, sentiment, confidence) VALUES (?, ?, ?)",
            (rev_id, "positive", 0.91),
        )
        conn.commit()

    api_data = client.get(f"/api/products/{p1}/reviews").get_json()
    assert api_data["has_synthetic_data"] is True

    rev_html = client.get("/reviews").get_data(as_text=True)
    assert "LABELLED SYNTHETIC REVIEW DATA (DEMO)" in rev_html

    prod_html = client.get(f"/product/{p1}").get_data(as_text=True)
    assert "labelled synthetic demo reviews" in prod_html.lower()
