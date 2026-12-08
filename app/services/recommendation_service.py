import json
from pathlib import Path
from typing import Any
from config.settings import BASE_DIR
from database.db import get_connection
from ml.recommendation.recommender import ShopSageRecommender

DATASET_PATH = BASE_DIR / "data" / "processed" / "shopsage_products_clean.csv"

_recommender: ShopSageRecommender | None = None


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
            conn.commit()


def get_recommender() -> ShopSageRecommender:
    global _recommender
    if _recommender is None:
        if not DATASET_PATH.exists():
            raise FileNotFoundError(f"Dataset not found at {DATASET_PATH}")
        _recommender = ShopSageRecommender(str(DATASET_PATH))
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
        item["db_id"] = code_map.get(item.get("product_id"))
    for item in payload.get("fallback_options", []):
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
