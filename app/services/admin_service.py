import csv
import io
import json
from typing import Any
from werkzeug.security import check_password_hash
from app.services.recommendation_service import invalidate_recommender_cache
from database.db import get_connection

CATEGORY_IMAGES = {
    "gaming": "/static/images/gaming.jpg",
    "ultrabook": "/static/images/ultrabook.jpg",
    "notebook": "/static/images/notebook.jpg",
    "2 in 1 convertible": "/static/images/convertible.jpg",
    "netbook": "/static/images/netbook.jpg",
    "workstation": "/static/images/workstation.jpg",
}

CSV_ATTRIBUTE_MAP = {
    "product_id": "Product Code",
    "ram": "RAM",
    "storage": "Storage",
    "cpu": "CPU",
    "gpu": "GPU",
    "screen_inches": "Screen Size",
    "screen_resolution": "Screen Resolution",
    "os": "OS",
    "weight": "Weight",
}

KEY_ATTRIBUTES = ["CPU", "RAM", "Storage", "GPU", "OS", "Weight"]


def authenticate_admin(identifier: str, password: str) -> dict[str, Any] | None:
    clean = (identifier or "").strip()
    if not clean or not password:
        return None
    short_name = clean.split("@")[0] if "@" in clean else clean
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, username, password_hash, role
            FROM users
            WHERE role = 'admin' AND (LOWER(username) = LOWER(?) OR LOWER(username) = LOWER(?))
            """,
            (clean, short_name),
        ).fetchone()
    if row is None or not check_password_hash(row["password_hash"], password):
        return None
    return {"id": row["id"], "username": row["username"], "role": row["role"]}


def log_admin_action(admin_id: int | None, action: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO admin_logs (admin_id, action) VALUES (?, ?)",
            (admin_id, action),
        )
        conn.commit()


def get_admin_logs(limit: int = 50) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT l.id, l.admin_id, COALESCE(u.username, 'system') AS username, l.action, l.timestamp
            FROM admin_logs l
            LEFT JOIN users u ON u.id = l.admin_id
            ORDER BY l.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_all_products_admin() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, title, brand, category, description, price, currency, image, source, is_active, updated_at
            FROM products
            ORDER BY id DESC
            """
        ).fetchall()
        attr_rows = conn.execute(
            "SELECT product_id, attribute_name, attribute_value FROM product_attributes"
        ).fetchall()

    attrs_map: dict[int, dict[str, str]] = {}
    for row in attr_rows:
        attrs_map.setdefault(row["product_id"], {})[row["attribute_name"]] = row["attribute_value"]

    items = []
    for row in rows:
        item = dict(row)
        item["attributes"] = attrs_map.get(row["id"], {})
        items.append(item)
    return items


def validate_product_payload(data: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    title = str(data.get("title") or "").strip()
    category = str(data.get("category") or "").strip()
    raw_price = data.get("price")

    if not title:
        return None, "title is required"
    if not category:
        return None, "category is required"
    try:
        price = float(raw_price)
    except (TypeError, ValueError):
        return None, "price must be a valid number"
    if price < 0:
        return None, "price cannot be negative"

    brand = str(data.get("brand") or "").strip() or None
    description = str(data.get("description") or "").strip() or None
    currency = str(data.get("currency") or "EUR").strip() or "EUR"
    image = str(data.get("image") or "").strip() or CATEGORY_IMAGES.get(category.lower(), "/static/images/notebook.jpg")
    source = str(data.get("source") or "admin_manual").strip()

    raw_attrs = data.get("attributes")
    attributes: dict[str, str] = {}
    if isinstance(raw_attrs, dict):
        for k, v in raw_attrs.items():
            key = str(k).strip()
            val = str(v or "").strip()
            if key and val:
                attributes[key] = val

    return {
        "title": title,
        "brand": brand,
        "category": category,
        "description": description,
        "price": price,
        "currency": currency,
        "image": image,
        "source": source,
        "attributes": attributes,
    }, None


def create_product_admin(data: dict[str, Any], admin_id: int | None) -> dict[str, Any]:
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO products (title, brand, category, description, price, currency, image, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["title"],
                data["brand"],
                data["category"],
                data["description"],
                data["price"],
                data["currency"],
                data["image"],
                data["source"],
            ),
        )
        product_id = cursor.lastrowid
        for attr_name, attr_val in data["attributes"].items():
            conn.execute(
                """
                INSERT INTO product_attributes (product_id, attribute_name, attribute_value)
                VALUES (?, ?, ?)
                """,
                (product_id, attr_name, attr_val),
            )
        conn.execute(
            "INSERT INTO admin_logs (admin_id, action) VALUES (?, ?)",
            (admin_id, f"Created product #{product_id}: {data['title']}"),
        )
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        conn.commit()
    invalidate_recommender_cache()
    result = dict(row)
    result["attributes"] = data["attributes"]
    return result


def update_product_admin(product_id: int, data: dict[str, Any], admin_id: int | None) -> dict[str, Any] | None:
    with get_connection() as conn:
        existing = conn.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
        if existing is None:
            return None

        conn.execute(
            """
            UPDATE products
            SET title = ?, brand = ?, category = ?, description = ?, price = ?,
                currency = ?, image = ?, source = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                data["title"],
                data["brand"],
                data["category"],
                data["description"],
                data["price"],
                data["currency"],
                data["image"],
                data["source"],
                product_id,
            ),
        )
        if data["attributes"]:
            for attr_name, attr_val in data["attributes"].items():
                existing_attr = conn.execute(
                    """
                    SELECT id FROM product_attributes
                    WHERE product_id = ? AND attribute_name = ?
                    """,
                    (product_id, attr_name),
                ).fetchone()
                if existing_attr is None:
                    conn.execute(
                        """
                        INSERT INTO product_attributes (product_id, attribute_name, attribute_value)
                        VALUES (?, ?, ?)
                        """,
                        (product_id, attr_name, attr_val),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE product_attributes
                        SET attribute_value = ?
                        WHERE id = ?
                        """,
                        (attr_val, existing_attr["id"]),
                    )
        conn.execute(
            "INSERT INTO admin_logs (admin_id, action) VALUES (?, ?)",
            (admin_id, f"Updated product #{product_id}: {data['title']}"),
        )
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        attr_rows = conn.execute(
            "SELECT attribute_name, attribute_value FROM product_attributes WHERE product_id = ?",
            (product_id,),
        ).fetchall()
        conn.commit()
    invalidate_recommender_cache()
    result = dict(row)
    result["attributes"] = {r["attribute_name"]: r["attribute_value"] for r in attr_rows}
    return result


def set_product_active(product_id: int, is_active: int, admin_id: int | None) -> bool:
    with get_connection() as conn:
        existing = conn.execute("SELECT id, title FROM products WHERE id = ?", (product_id,)).fetchone()
        if existing is None:
            return False
        conn.execute(
            "UPDATE products SET is_active = ?, updated_at = datetime('now') WHERE id = ?",
            (1 if is_active else 0, product_id),
        )
        verb = "Activated" if is_active else "Deactivated"
        conn.execute(
            "INSERT INTO admin_logs (admin_id, action) VALUES (?, ?)",
            (admin_id, f"{verb} product #{product_id}: {existing['title']}"),
        )
        conn.commit()
    invalidate_recommender_cache()
    return True


def import_csv_text(filename: str, csv_text: str, admin_id: int | None) -> dict[str, Any]:
    imported_count = 0
    rejected_rows: list[dict[str, Any]] = []
    duplicate_count = 0

    reader = csv.DictReader(io.StringIO(csv_text))
    if not reader.fieldnames:
        return {
            "filename": filename,
            "imported_count": 0,
            "rejected_count": 1,
            "duplicate_count": 0,
            "rejected_rows": [{"row": 1, "title": "", "reason": "CSV file is empty or missing headers"}],
        }

    with get_connection() as conn:
        for row_num, row in enumerate(reader, start=2):
            title = (row.get("title") or "").strip()
            category = (row.get("category") or "").strip()
            raw_price = (row.get("price") or "").strip()
            brand = (row.get("brand") or "").strip()
            product_code = (row.get("product_id") or "").strip()

            if not title:
                rejected_rows.append({"row": row_num, "title": "", "reason": "Missing required title"})
                continue
            if not category:
                rejected_rows.append({"row": row_num, "title": title, "reason": "Missing required category"})
                continue
            try:
                price = float(raw_price)
            except ValueError:
                rejected_rows.append({"row": row_num, "title": title, "reason": "Invalid or missing numeric price"})
                continue
            if price < 0:
                rejected_rows.append({"row": row_num, "title": title, "reason": "Price cannot be negative"})
                continue

            dup = None
            if product_code:
                dup = conn.execute(
                    """
                    SELECT product_id FROM product_attributes
                    WHERE attribute_name = 'Product Code' AND attribute_value = ?
                    """,
                    (product_code,),
                ).fetchone()
            if dup is None:
                dup = conn.execute(
                    """
                    SELECT id FROM products
                    WHERE LOWER(title) = LOWER(?) AND LOWER(COALESCE(brand, '')) = LOWER(?) AND price = ?
                    """,
                    (title, brand, price),
                ).fetchone()
            if dup is not None:
                duplicate_count += 1
                rejected_rows.append({"row": row_num, "title": title, "reason": "Duplicate catalogue entry detected"})
                continue

            description = (row.get("description") or "").strip() or None
            currency = (row.get("currency") or "EUR").strip() or "EUR"
            image = (row.get("image") or "").strip() or CATEGORY_IMAGES.get(category.lower(), "/static/images/notebook.jpg")
            source = (row.get("data_source") or filename).strip()

            cursor = conn.execute(
                """
                INSERT INTO products (title, brand, category, description, price, currency, image, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (title, brand or None, category, description, price, currency, image, source),
            )
            pid = cursor.lastrowid
            for col_name, attr_label in CSV_ATTRIBUTE_MAP.items():
                val = (row.get(col_name) or "").strip()
                if not val:
                    continue
                if col_name == "screen_inches":
                    val = f"{val} inch"
                conn.execute(
                    """
                    INSERT INTO product_attributes (product_id, attribute_name, attribute_value)
                    VALUES (?, ?, ?)
                    """,
                    (pid, attr_label, val),
                )
            imported_count += 1

        rejected_count = len(rejected_rows)
        conn.execute(
            """
            INSERT INTO import_logs (filename, imported_count, rejected_count)
            VALUES (?, ?, ?)
            """,
            (filename, imported_count, rejected_count),
        )
        conn.execute(
            "INSERT INTO admin_logs (admin_id, action) VALUES (?, ?)",
            (admin_id, f"Imported CSV '{filename}': {imported_count} imported, {rejected_count} rejected"),
        )
        conn.commit()
    invalidate_recommender_cache()

    return {
        "filename": filename,
        "imported_count": imported_count,
        "rejected_count": len(rejected_rows),
        "duplicate_count": duplicate_count,
        "rejected_rows": rejected_rows,
    }


def get_data_quality_report() -> dict[str, Any]:
    with get_connection() as conn:
        total = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        active = conn.execute("SELECT COUNT(*) FROM products WHERE is_active = 1").fetchone()[0]
        inactive = total - active

        missing_fields = {
            "brand": conn.execute("SELECT COUNT(*) FROM products WHERE brand IS NULL OR TRIM(brand) = ''").fetchone()[0],
            "description": conn.execute("SELECT COUNT(*) FROM products WHERE description IS NULL OR TRIM(description) = ''").fetchone()[0],
            "image": conn.execute("SELECT COUNT(*) FROM products WHERE image IS NULL OR TRIM(image) = ''").fetchone()[0],
            "source": conn.execute("SELECT COUNT(*) FROM products WHERE source IS NULL OR TRIM(source) = ''").fetchone()[0],
        }

        missing_attributes = {}
        for attr in KEY_ATTRIBUTES:
            present = conn.execute(
                "SELECT COUNT(DISTINCT product_id) FROM product_attributes WHERE attribute_name = ?",
                (attr,),
            ).fetchone()[0]
            missing_attributes[attr] = max(0, total - present)

        category_rows = conn.execute(
            "SELECT category, COUNT(*) AS count FROM products GROUP BY category ORDER BY count DESC"
        ).fetchall()

        import_rows = conn.execute(
            "SELECT id, filename, imported_count, rejected_count, created_at FROM import_logs ORDER BY id DESC LIMIT 20"
        ).fetchall()

    total_checks = total * (len(missing_fields) + len(KEY_ATTRIBUTES)) if total else 0
    total_missing = sum(missing_fields.values()) + sum(missing_attributes.values())
    completeness_pct = round(((total_checks - total_missing) / total_checks) * 100, 1) if total_checks else 0.0

    return {
        "total_products": total,
        "active_products": active,
        "inactive_products": inactive,
        "completeness_pct": completeness_pct,
        "missing_fields": missing_fields,
        "missing_attributes": missing_attributes,
        "categories": [dict(r) for r in category_rows],
        "import_history": [dict(r) for r in import_rows],
    }


def get_system_model_info() -> dict[str, Any]:
    with get_connection() as conn:
        categories = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT category FROM products WHERE is_active = 1 ORDER BY category ASC"
            ).fetchall()
        ]
        sources = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT source FROM products WHERE source IS NOT NULL AND TRIM(source) != ''"
            ).fetchall()
        ]
        product_count = conn.execute("SELECT COUNT(*) FROM products WHERE is_active = 1").fetchone()[0]
        review_count = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
        model_rows = conn.execute(
            "SELECT model_name, version, metrics, updated_at FROM model_metadata ORDER BY id DESC"
        ).fetchall()

    models = []
    for row in model_rows:
        item = dict(row)
        try:
            item["metrics"] = json.loads(item["metrics"]) if item["metrics"] else {}
        except ValueError:
            pass
        models.append(item)

    return {
        "service": "ShopSage AI",
        "vertical": "Laptops & Accessories",
        "active_products": product_count,
        "review_count": review_count,
        "supported_categories": categories,
        "dataset_sources": sources,
        "models": models,
        "limitations": [
            "Catalogue prices and specs are static snapshots from disclosed datasets and may not reflect live market pricing.",
            "Recommendations rely on content-based TF-IDF similarity and explicit attributes; missing attributes are never invented.",
            "ShopSage AI is a decision-support tool and does not process real payments, verify seller authenticity, or guarantee product availability.",
            "Review sentiment insights require a connected review dataset; insufficient-data warnings are shown when review evidence is limited.",
        ],
    }
