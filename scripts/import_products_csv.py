import csv
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from database.db import get_connection, init_db

DEFAULT_CSV_PATH = ROOT_DIR / "data" / "processed" / "shopsage_products_clean.csv"

ATTRIBUTE_COLUMNS = {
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

CATEGORY_IMAGES = {
    "gaming": "/static/images/gaming.jpg",
    "ultrabook": "/static/images/ultrabook.jpg",
    "notebook": "/static/images/notebook.jpg",
    "2 in 1 convertible": "/static/images/convertible.jpg",
    "netbook": "/static/images/netbook.jpg",
    "workstation": "/static/images/workstation.jpg",
}


def import_products_from_csv(csv_path: Path = DEFAULT_CSV_PATH, clear_seed: bool = True) -> dict:
    init_db()
    imported_count = 0
    rejected_count = 0

    with get_connection() as conn:
        if clear_seed:
            conn.execute("DELETE FROM products WHERE source = ?", ("seed",))

        with csv_path.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)

            for row in reader:
                title = (row.get("title") or "").strip()
                category = (row.get("category") or "").strip()
                raw_price = (row.get("price") or "").strip()
                product_code = (row.get("product_id") or "").strip()

                if not title or not category or not raw_price:
                    rejected_count += 1
                    continue

                try:
                    price = float(raw_price)
                except ValueError:
                    rejected_count += 1
                    continue

                if price < 0:
                    rejected_count += 1
                    continue

                if product_code:
                    existing = conn.execute(
                        """
                        SELECT product_id FROM product_attributes
                        WHERE attribute_name = ? AND attribute_value = ?
                        """,
                        ("Product Code", product_code),
                    ).fetchone()
                    if existing is not None:
                        continue

                brand = (row.get("brand") or "").strip() or None
                description = (row.get("description") or "").strip() or None
                currency = (row.get("currency") or "EUR").strip() or "EUR"
                image = (row.get("image") or "").strip() or CATEGORY_IMAGES.get(category.lower(), "/static/images/notebook.jpg")
                source = (row.get("data_source") or "csv_import").strip()
                updated_at = (row.get("last_updated") or "").strip()

                if updated_at:
                    cursor = conn.execute(
                        """
                        INSERT INTO products (title, brand, category, description, price, currency, image, source, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (title, brand, category, description, price, currency, image, source, updated_at),
                    )
                else:
                    cursor = conn.execute(
                        """
                        INSERT INTO products (title, brand, category, description, price, currency, image, source)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (title, brand, category, description, price, currency, image, source),
                    )

                db_product_id = cursor.lastrowid

                for col_name, attr_label in ATTRIBUTE_COLUMNS.items():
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
                        (db_product_id, attr_label, val),
                    )

                imported_count += 1

        conn.execute(
            """
            INSERT INTO import_logs (filename, imported_count, rejected_count)
            VALUES (?, ?, ?)
            """,
            (csv_path.name, imported_count, rejected_count),
        )
        conn.commit()

    return {
        "filename": csv_path.name,
        "imported_count": imported_count,
        "rejected_count": rejected_count,
    }


if __name__ == "__main__":
    summary = import_products_from_csv()
    print(
        f"Import complete ({summary['filename']}): "
        f"{summary['imported_count']} imported, {summary['rejected_count']} rejected."
    )
