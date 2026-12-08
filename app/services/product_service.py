from typing import Any
from database.db import get_connection
from ml.recommendation.recommender import normalize_query


SORT_OPTIONS = {
    "newest": "p.updated_at DESC, p.id DESC",
    "price_asc": "p.price ASC, p.id ASC",
    "price_desc": "p.price DESC, p.id ASC",
    "rating_desc": "avg_rating DESC, review_count DESC, p.id ASC",
}


def list_products(
    search: str | None = None,
    category: str | None = None,
    brand: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    sort_by: str = "newest",
    page: int = 1,
    limit: int = 20,
) -> dict[str, Any]:
    conditions = ["p.is_active = 1"]
    params: list[Any] = []

    if search:
        clean_search = normalize_query(search)
        if clean_search:
            pattern = f"%{clean_search}%"
            conditions.append("(p.title LIKE ? OR p.brand LIKE ? OR p.description LIKE ?)")
            params.extend([pattern, pattern, pattern])

    if category:
        conditions.append("LOWER(p.category) = LOWER(?)")
        params.append(category.strip())

    if brand:
        conditions.append("LOWER(p.brand) = LOWER(?)")
        params.append(brand.strip())

    if min_price is not None:
        conditions.append("p.price >= ?")
        params.append(min_price)

    if max_price is not None:
        conditions.append("p.price <= ?")
        params.append(max_price)

    where_clause = " AND ".join(conditions)
    order_clause = SORT_OPTIONS.get(sort_by, SORT_OPTIONS["newest"])
    offset = (page - 1) * limit

    with get_connection() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM products p WHERE {where_clause}",
            params,
        ).fetchone()[0]

        query = f"""
            SELECT
                p.id,
                p.title,
                p.brand,
                p.category,
                p.description,
                p.price,
                p.currency,
                p.image,
                p.source,
                p.updated_at,
                COUNT(r.id) AS review_count,
                CASE
                    WHEN COUNT(r.id) > 0 THEN ROUND(AVG(r.rating), 2)
                    ELSE NULL
                END AS avg_rating
            FROM products p
            LEFT JOIN reviews r ON r.product_id = p.id
            WHERE {where_clause}
            GROUP BY p.id
            ORDER BY {order_clause}
            LIMIT ? OFFSET ?
        """
        rows = conn.execute(query, [*params, limit, offset]).fetchall()

    items = [dict(row) for row in rows]
    return {
        "items": items,
        "total": total,
        "page": page,
        "limit": limit,
    }


def get_product_by_id(product_id: int) -> dict[str, Any] | None:
    with get_connection() as conn:
        product_row = conn.execute(
            """
            SELECT
                p.id,
                p.title,
                p.brand,
                p.category,
                p.description,
                p.price,
                p.currency,
                p.image,
                p.source,
                p.updated_at,
                COUNT(r.id) AS review_count,
                CASE
                    WHEN COUNT(r.id) > 0 THEN ROUND(AVG(r.rating), 2)
                    ELSE NULL
                END AS avg_rating
            FROM products p
            LEFT JOIN reviews r ON r.product_id = p.id
            WHERE p.id = ? AND p.is_active = 1
            GROUP BY p.id
            """,
            (product_id,),
        ).fetchone()

        if product_row is None:
            return None

        attr_rows = conn.execute(
            """
            SELECT attribute_name, attribute_value
            FROM product_attributes
            WHERE product_id = ?
            ORDER BY attribute_name ASC
            """,
            (product_id,),
        ).fetchall()

    product = dict(product_row)
    product["attributes"] = {
        row["attribute_name"]: row["attribute_value"] for row in attr_rows
    }
    return product


def get_categories_and_brands() -> dict[str, list[str]]:
    with get_connection() as conn:
        category_rows = conn.execute(
            """
            SELECT DISTINCT category
            FROM products
            WHERE is_active = 1 AND category IS NOT NULL AND TRIM(category) != ''
            ORDER BY category ASC
            """
        ).fetchall()

        brand_rows = conn.execute(
            """
            SELECT DISTINCT brand
            FROM products
            WHERE is_active = 1 AND brand IS NOT NULL AND TRIM(brand) != ''
            ORDER BY brand ASC
            """
        ).fetchall()

    return {
        "categories": [row["category"] for row in category_rows],
        "brands": [row["brand"] for row in brand_rows],
    }


def compare_products(product_ids: list[int]) -> dict[str, Any]:
    unique_ids = list(dict.fromkeys(product_ids))
    products = []
    missing_ids = []

    for pid in unique_ids:
        product = get_product_by_id(pid)
        if product is None:
            missing_ids.append(pid)
        else:
            products.append(product)

    all_attributes = sorted(
        {
            attr_name
            for product in products
            for attr_name in product["attributes"].keys()
        }
    )

    spec_matrix = {}
    for attr_name in all_attributes:
        spec_matrix[attr_name] = {
            str(product["id"]): product["attributes"].get(attr_name)
            for product in products
        }

    return {
        "products": products,
        "attribute_keys": all_attributes,
        "specifications": spec_matrix,
        "missing_ids": missing_ids,
    }
