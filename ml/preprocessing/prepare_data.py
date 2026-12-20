import re
import sys
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.sentiment.sentiment_model import clean_review_text, rating_to_sentiment

CATEGORY_NORMALIZATION = {
    "2 in 1 convertible": "2 in 1 Convertible",
    "gaming": "Gaming",
    "netbook": "Netbook",
    "notebook": "Notebook",
    "ultrabook": "Ultrabook",
    "workstation": "Workstation",
}


def clean_products_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Clean, deduplicate, and normalise a raw laptop catalogue DataFrame."""
    raw_count = len(df)
    cleaned = df.copy()

    for col in ("title", "brand", "category", "currency", "ram", "storage", "cpu", "gpu", "os"):
        if col in cleaned.columns:
            cleaned[col] = cleaned[col].fillna("").astype(str).str.strip()

    cleaned["price"] = pd.to_numeric(cleaned.get("price"), errors="coerce")
    cleaned = cleaned[
        (cleaned["title"] != "")
        & (cleaned["category"] != "")
        & cleaned["price"].notna()
        & (cleaned["price"] >= 0)
    ].copy()

    cleaned["category"] = cleaned["category"].apply(
        lambda c: CATEGORY_NORMALIZATION.get(c.lower(), c.title())
    )
    if "currency" in cleaned.columns:
        cleaned["currency"] = cleaned["currency"].replace("", "EUR")
    else:
        cleaned["currency"] = "EUR"

    dedup_cols = [c for c in ("product_id", "title", "brand", "price") if c in cleaned.columns]
    if "product_id" in dedup_cols:
        cleaned = cleaned.drop_duplicates(subset=["product_id"], keep="first")
    if all(c in cleaned.columns for c in ("title", "brand", "price")):
        cleaned = cleaned.drop_duplicates(subset=["title", "brand", "price"], keep="first")

    report = {
        "raw_rows": raw_count,
        "clean_rows": len(cleaned),
        "dropped_or_deduplicated": raw_count - len(cleaned),
        "categories": cleaned["category"].value_counts().to_dict(),
    }
    return cleaned.reset_index(drop=True), report


def clean_reviews_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Clean, deduplicate, and label a raw product reviews DataFrame."""
    raw_count = len(df)
    cleaned = df.copy()

    cleaned["product_id"] = cleaned.get("product_id", "").fillna("").astype(str).str.strip()
    cleaned["review_text"] = cleaned.get("review_text", "").fillna("").astype(str).str.strip()
    cleaned["normalized_text"] = cleaned["review_text"].apply(clean_review_text)
    cleaned["rating"] = pd.to_numeric(cleaned.get("rating"), errors="coerce")

    cleaned = cleaned[
        (cleaned["product_id"] != "")
        & (cleaned["normalized_text"] != "")
        & cleaned["rating"].notna()
        & (cleaned["rating"] >= 1.0)
        & (cleaned["rating"] <= 5.0)
    ].copy()

    cleaned = cleaned.drop_duplicates(subset=["product_id", "normalized_text"], keep="first")
    cleaned["sentiment"] = cleaned["rating"].apply(lambda r: rating_to_sentiment(float(r)))
    if "source" in cleaned.columns:
        cleaned["source"] = cleaned["source"].fillna("unknown").astype(str).str.strip()
    else:
        cleaned["source"] = "unknown"

    report = {
        "raw_rows": raw_count,
        "clean_rows": len(cleaned),
        "dropped_or_deduplicated": raw_count - len(cleaned),
        "class_distribution": cleaned["sentiment"].value_counts().to_dict(),
        "unique_products": int(cleaned["product_id"].nunique()),
    }
    return cleaned.drop(columns=["normalized_text"]).reset_index(drop=True), report


def audit_processed_files() -> dict:
    """Inspect existing processed product and review CSVs and print summary audits."""
    products_path = ROOT_DIR / "data" / "processed" / "shopsage_products_clean.csv"
    reviews_path = ROOT_DIR / "data" / "processed" / "shopsage_reviews_synthetic.csv"

    summary = {}
    if products_path.exists():
        _, p_report = clean_products_dataframe(pd.read_csv(products_path))
        summary["products"] = p_report
    if reviews_path.exists():
        _, r_report = clean_reviews_dataframe(pd.read_csv(reviews_path))
        summary["reviews"] = r_report
    return summary


if __name__ == "__main__":
    audit = audit_processed_files()
    print("Preprocessing Audit Summary:")
    for section, data in audit.items():
        print(f"  [{section}] {data}")
