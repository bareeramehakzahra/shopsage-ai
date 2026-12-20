import json
from typing import Any
import pandas as pd
from database.db import get_connection
from ml.recommendation.recommender import ShopSageRecommender

_recommender: ShopSageRecommender | None = None

DATAFRAME_COLUMNS = [
    "db_id",
    "product_id",
    "title",
    "brand",
    "category",
    "price",
    "currency",
    "ram",
    "storage",
    "cpu",
    "gpu",
    "screen_inches",
    "screen_resolution",
    "os",
    "weight",
    "description",
]


def invalidate_recommender_cache() -> None:
    """Clear the cached recommender so the next query reloads active SQLite products."""
    global _recommender
    _recommender = None


def _sync_model_metadata(total_products: int) -> None:
    metrics = json.dumps({"catalog_size": total_products, "min_tfidf_score": 0.08})
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM model_metadata WHERE model_name = ? AND version = ?",
            ("tfidf_recommender", "1.0"),
        ).fetchone()
        if existing is None:
            conn.execute(
                """
                INSERT INTO model_metadata (model_name, version, metrics)
                VALUES (?, ?, ?)
                """,
                ("tfidf_recommender", "1.0", metrics),
            )
        else:
            conn.execute(
                """
                UPDATE model_metadata
                SET metrics = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (metrics, existing["id"]),
            )
        conn.commit()


def _load_active_products_dataframe() -> pd.DataFrame:
    """Load all active products and attributes from SQLite into a DataFrame."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, title, brand, category, description, price, currency
            FROM products
            WHERE is_active = 1
            ORDER BY id ASC
            """
        ).fetchall()
        attr_rows = conn.execute(
            "SELECT product_id, attribute_name, attribute_value FROM product_attributes"
        ).fetchall()

    attrs_by_id: dict[int, dict[str, str]] = {}
    for row in attr_rows:
        attrs_by_id.setdefault(row["product_id"], {})[row["attribute_name"]] = row["attribute_value"]

    records = []
    for row in rows:
        pid = int(row["id"])
        attrs = attrs_by_id.get(pid, {})
        screen_raw = attrs.get("Screen Size", "")
        screen_clean = screen_raw.replace(" inch", "").strip() if screen_raw else ""
        records.append({
            "db_id": pid,
            "product_id": attrs.get("Product Code") or f"DB-{pid}",
            "title": row["title"] or "",
            "brand": row["brand"] or "",
            "category": row["category"] or "",
            "price": float(row["price"] or 0.0),
            "currency": row["currency"] or "EUR",
            "ram": attrs.get("RAM") or "",
            "storage": attrs.get("Storage") or "",
            "cpu": attrs.get("CPU") or "",
            "gpu": attrs.get("GPU") or "",
            "screen_inches": screen_clean,
            "screen_resolution": attrs.get("Screen Resolution") or "",
            "os": attrs.get("OS") or "",
            "weight": attrs.get("Weight") or "",
            "description": row["description"] or "",
        })

    if not records:
        return pd.DataFrame(columns=DATAFRAME_COLUMNS)
    return pd.DataFrame(records, columns=DATAFRAME_COLUMNS)


def get_recommender() -> ShopSageRecommender:
    global _recommender
    if _recommender is None:
        df = _load_active_products_dataframe()
        _recommender = ShopSageRecommender(df=df)
        _sync_model_metadata(len(_recommender.df))
    return _recommender


def _load_product_code_map() -> dict[str, int]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT pa.attribute_value AS code, p.id AS db_id
            FROM product_attributes pa
            JOIN products p ON p.id = pa.product_id
            WHERE pa.attribute_name = ? AND p.is_active = 1
            """,
            ("Product Code",),
        ).fetchall()
    return {row["code"]: row["db_id"] for row in rows}


def _attach_db_ids(payload: dict[str, Any], code_map: dict[str, int]) -> dict[str, Any]:
    for item in payload.get("results", []):
        if item.get("db_id") is None:
            item["db_id"] = code_map.get(item.get("product_id"))
    for item in payload.get("fallback_options", []):
        if item.get("db_id") is None:
            item["db_id"] = code_map.get(item.get("product_id"))
    return payload


def get_recommendations(
    query: str,
    top_k: int = 5,
    method: str = "tfidf",
    compare: bool = False,
) -> dict[str, Any]:
    recommender = get_recommender()
    code_map = _load_product_code_map()

    if compare:
        result = recommender.compare_methods(query, top_k=top_k)
        result["baseline"] = _attach_db_ids(result["baseline"], code_map)
        result["tfidf"] = _attach_db_ids(result["tfidf"], code_map)
        return result

    result = recommender.recommend(query, top_k=top_k, method=method)
    return _attach_db_ids(result, code_map)
