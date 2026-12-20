import csv
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from database.db import get_connection, init_db
from ml.sentiment.sentiment_model import SentimentModelBundle, rating_to_sentiment

DEFAULT_ARTIFACT_PATH = ROOT_DIR / "ml" / "artifacts" / "sentiment_model.joblib"


def import_reviews_from_csv(
    csv_path: Path,
    artifact_path: Path = DEFAULT_ARTIFACT_PATH,
) -> dict[str, int]:
    """Import review rows into SQLite and generate sentiment predictions."""
    init_db()
    model = SentimentModelBundle.load(artifact_path) if artifact_path.exists() else None

    imported = 0
    rejected = 0

    with get_connection() as conn:
        code_rows = conn.execute(
            "SELECT product_id, attribute_value FROM product_attributes WHERE attribute_name = 'Product Code'"
        ).fetchall()
        code_to_id = {r["attribute_value"]: int(r["product_id"]) for r in code_rows}
        valid_ids = {
            int(r["id"]) for r in conn.execute("SELECT id FROM products").fetchall()
        }

        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                raw_pid = (row.get("product_id") or "").strip()
                review_text = (row.get("review_text") or "").strip()
                raw_rating = (row.get("rating") or "").strip()
                source = (row.get("source") or csv_path.name).strip()

                db_pid = None
                if raw_pid in code_to_id:
                    db_pid = code_to_id[raw_pid]
                elif raw_pid.isdigit() and int(raw_pid) in valid_ids:
                    db_pid = int(raw_pid)

                if db_pid is None or not review_text:
                    rejected += 1
                    continue

                try:
                    rating = float(raw_rating)
                except ValueError:
                    rejected += 1
                    continue

                if rating < 1.0 or rating > 5.0:
                    rejected += 1
                    continue

                duplicate = conn.execute(
                    "SELECT id FROM reviews WHERE product_id = ? AND review_text = ?",
                    (db_pid, review_text),
                ).fetchone()
                if duplicate is not None:
                    rejected += 1
                    continue

                cursor = conn.execute(
                    """
                    INSERT INTO reviews (product_id, review_text, rating, source)
                    VALUES (?, ?, ?, ?)
                    """,
                    (db_pid, review_text, rating, source),
                )
                review_id = cursor.lastrowid

                if model is not None:
                    pred = model.predict(review_text)
                    sentiment = pred["sentiment"]
                    confidence = pred["confidence"]
                else:
                    sentiment = rating_to_sentiment(rating)
                    confidence = 1.0

                conn.execute(
                    """
                    INSERT INTO review_predictions (review_id, sentiment, confidence)
                    VALUES (?, ?, ?)
                    """,
                    (review_id, sentiment, confidence),
                )
                imported += 1

        conn.commit()

    return {"imported": imported, "rejected": rejected}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/import_reviews_csv.py <path-to-reviews.csv>")
        sys.exit(1)

    csv_file = Path(sys.argv[1])
    if not csv_file.exists():
        print(f"File not found: {csv_file}")
        sys.exit(1)

    summary = import_reviews_from_csv(csv_file)
    print(f"Review import complete: {summary['imported']} imported, {summary['rejected']} rejected.")
