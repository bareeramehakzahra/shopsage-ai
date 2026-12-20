import csv
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from database.db import get_connection, init_db
from ml.sentiment.sentiment_model import (
    SENTIMENT_CLASSES,
    SentimentModelBundle,
    clean_review_text,
    rating_to_sentiment,
)

DEFAULT_ARTIFACT_PATH = ROOT_DIR / "ml" / "artifacts" / "sentiment_model.joblib"


def train_from_csv(csv_path: Path, artifact_path: Path = DEFAULT_ARTIFACT_PATH) -> dict:
    texts: list[str] = []
    labels: list[str] = []
    product_ids: list[str] = []
    seen_texts: set[str] = set()

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_text = (row.get("review_text") or "").strip()
            norm = clean_review_text(raw_text)
            if not norm or norm in seen_texts:
                continue

            raw_sentiment = (row.get("sentiment") or "").strip().lower()
            if raw_sentiment in SENTIMENT_CLASSES:
                label = raw_sentiment
            else:
                try:
                    rating = float(row.get("rating") or "")
                except ValueError:
                    continue
                label = rating_to_sentiment(rating)

            seen_texts.add(norm)
            texts.append(raw_text)
            labels.append(label)
            product_ids.append((row.get("product_id") or "").strip() or str(len(texts)))

    if len(texts) < 8:
        raise ValueError("Need at least 8 unique reviews to train and evaluate sentiment model.")

    bundle = SentimentModelBundle()
    metrics = bundle.train_and_evaluate(texts, labels, product_ids=product_ids)
    bundle.save(artifact_path)

    init_db()
    summary_metrics = {
        "split_strategy": metrics["split_strategy"],
        "train_size": metrics["train_size"],
        "test_size": metrics["test_size"],
        "baseline_macro_f1": metrics["baseline_macro_f1"],
        "final_macro_f1": metrics["final_macro_f1"],
    }
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM model_metadata WHERE model_name = ? AND version = ?",
            ("sentiment_classifier", "1.0"),
        )
        conn.execute(
            "INSERT INTO model_metadata (model_name, version, metrics) VALUES (?, ?, ?)",
            ("sentiment_classifier", "1.0", json.dumps(summary_metrics)),
        )
        conn.commit()

    return metrics


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python ml/sentiment/train_and_eval.py <path-to-reviews.csv>")
        sys.exit(1)

    csv_file = Path(sys.argv[1])
    if not csv_file.exists():
        print(f"File not found: {csv_file}")
        sys.exit(1)

    result = train_from_csv(csv_file)
    print(f"Split: {result['split_strategy']} (train={result['train_size']}, test={result['test_size']})")
    print(f"Baseline ({result['baseline_model']}) Macro F1: {result['baseline_macro_f1']}")
    print(f"Final ({result['final_model']}) Macro F1: {result['final_macro_f1']}")
    print(f"Labels: {result['labels']}")
    print(f"Confusion Matrix: {result['confusion_matrix']}")
    if result["error_examples"]:
        print("Sample Errors:")
        for err in result["error_examples"]:
            print(f"  - actual={err['actual']} predicted={err['predicted']}: {err['text'][:100]}")
