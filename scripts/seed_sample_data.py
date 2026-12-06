import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from database.db import get_connection, init_db


SAMPLE_PRODUCTS = [
    {
        "title": "ASUS ROG Strix G16",
        "brand": "ASUS",
        "category": "Gaming Laptops",
        "description": "16-inch gaming laptop built for high frame rates and heavy multitasking.",
        "price": 1399.99,
        "currency": "USD",
        "image": "/static/images/rog-strix-g16.jpg",
        "source": "seed",
        "attributes": {
            "CPU": "Intel Core i7-13650HX",
            "GPU": "NVIDIA GeForce RTX 4060",
            "RAM": "16GB DDR5",
            "Storage": "1TB NVMe SSD",
            "Display": "16-inch FHD+ 165Hz",
        },
        "reviews": [
            {"review_text": "Runs modern games smoothly and thermals stay under control.", "rating": 4.8, "source": "seed"},
            {"review_text": "Great screen and keyboard, though the charger is a bit heavy.", "rating": 4.3, "source": "seed"},
        ],
    },
    {
        "title": "Lenovo ThinkPad X1 Carbon Gen 11",
        "brand": "Lenovo",
        "category": "Business Laptops",
        "description": "Lightweight carbon-fiber business ultrabook with strong battery life.",
        "price": 1499.00,
        "currency": "USD",
        "image": "/static/images/thinkpad-x1-carbon.jpg",
        "source": "seed",
        "attributes": {
            "CPU": "Intel Core i7-1355U",
            "RAM": "16GB LPDDR5",
            "Storage": "512GB NVMe SSD",
            "Display": "14-inch WUXGA IPS",
            "Weight": "1.12 kg",
        },
        "reviews": [
            {"review_text": "Best typing experience on a laptop and super light to carry.", "rating": 4.9, "source": "seed"},
        ],
    },
    {
        "title": "Samsung 990 PRO 1TB NVMe SSD",
        "brand": "Samsung",
        "category": "SSDs",
        "description": "High-speed PCIe 4.0 internal SSD for gaming rigs and creator laptops.",
        "price": 109.99,
        "currency": "USD",
        "image": "/static/images/samsung-990-pro.jpg",
        "source": "seed",
        "attributes": {
            "Capacity": "1TB",
            "Interface": "PCIe Gen 4.0 x4 NVMe",
            "Form Factor": "M.2 2280",
            "Read Speed": "7450 MB/s",
        },
        "reviews": [
            {"review_text": "Noticeably faster boot times and file transfers.", "rating": 4.7, "source": "seed"},
            {"review_text": "Easy installation in my laptop second M.2 slot.", "rating": 4.6, "source": "seed"},
        ],
    },
    {
        "title": "Logitech MX Master 3S",
        "brand": "Logitech",
        "category": "Mouse",
        "description": "Ergonomic wireless productivity mouse with quiet clicks and fast scroll wheel.",
        "price": 99.99,
        "currency": "USD",
        "image": "/static/images/mx-master-3s.jpg",
        "source": "seed",
        "attributes": {
            "Connectivity": "Bluetooth / Logi Bolt USB",
            "DPI": "8000 DPI",
            "Charging": "USB-C",
        },
        "reviews": [
            {"review_text": "Super comfortable for long coding sessions.", "rating": 4.8, "source": "seed"},
        ],
    },
    {
        "title": "Keychron K2 Wireless Mechanical Keyboard",
        "brand": "Keychron",
        "category": "Keyboards",
        "description": "Compact 75% wireless mechanical keyboard compatible with Windows and macOS.",
        "price": 89.00,
        "currency": "USD",
        "image": "/static/images/keychron-k2.jpg",
        "source": "seed",
        "attributes": {
            "Layout": "75% Compact",
            "Connectivity": "Bluetooth 5.1 / USB-C",
            "Switch Type": "Gateron Brown",
        },
        "reviews": [],
    },
]


def seed_data() -> None:
    init_db()
    inserted_products = 0

    with get_connection() as conn:
        for item in SAMPLE_PRODUCTS:
            existing = conn.execute(
                "SELECT id FROM products WHERE title = ?",
                (item["title"],),
            ).fetchone()

            if existing is not None:
                continue

            cursor = conn.execute(
                """
                INSERT INTO products (title, brand, category, description, price, currency, image, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["title"],
                    item["brand"],
                    item["category"],
                    item["description"],
                    item["price"],
                    item["currency"],
                    item["image"],
                    item["source"],
                ),
            )
            product_id = cursor.lastrowid

            for attr_name, attr_value in item["attributes"].items():
                conn.execute(
                    """
                    INSERT INTO product_attributes (product_id, attribute_name, attribute_value)
                    VALUES (?, ?, ?)
                    """,
                    (product_id, attr_name, attr_value),
                )

            for review in item["reviews"]:
                conn.execute(
                    """
                    INSERT INTO reviews (product_id, review_text, rating, source)
                    VALUES (?, ?, ?, ?)
                    """,
                    (product_id, review["review_text"], review["rating"], review["source"]),
                )

            inserted_products += 1

        conn.commit()

    print(f"Seed complete. Inserted {inserted_products} new products.")


if __name__ == "__main__":
    seed_data()
