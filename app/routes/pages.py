from flask import Flask, abort, jsonify, render_template, request
from app.services.product_service import get_categories_and_brands, get_product_by_id
from app.services.recommendation_service import get_recommendations
from database.db import get_connection


CATEGORY_IMAGES = {
    "gaming": "/static/images/gaming.jpg",
    "ultrabook": "/static/images/ultrabook.jpg",
    "notebook": "/static/images/notebook.jpg",
    "2 in 1 convertible": "/static/images/convertible.jpg",
    "netbook": "/static/images/netbook.jpg",
    "workstation": "/static/images/workstation.jpg",
}


def _to_template_product(product: dict, explanation: str | None = None) -> dict:
    attrs = product.get("attributes", {})
    category = product.get("category") or ""
    image_url = product.get("image") or CATEGORY_IMAGES.get(category.lower(), "/static/images/notebook.jpg")
    return {
        "id": product["id"],
        "name": product["title"],
        "brand": product.get("brand") or "",
        "category": category,
        "price": product.get("price") or 0.0,
        "currency": product.get("currency") or "EUR",
        "image_url": image_url,
        "processor": attrs.get("CPU") or "",
        "ram": attrs.get("RAM") or "",
        "storage": attrs.get("Storage") or "",
        "gpu": attrs.get("GPU") or "",
        "screen": attrs.get("Screen Size") or "",
        "os": attrs.get("OS") or "",
        "weight": attrs.get("Weight") or "",
        "source": product.get("source") or "",
        "updated_at": product.get("updated_at") or "",
        "explanation": explanation or "",
    }


def _load_all_template_products() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, title, brand, category, description, price, currency, image, source, updated_at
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

    products = []
    for row in rows:
        item = dict(row)
        item["attributes"] = attrs_by_id.get(row["id"], {})
        products.append(_to_template_product(item))
    return products


def _filter_products(
    products: list[dict],
    brands: list[str],
    categories: list[str],
    processors: list[str],
    min_price: float | None,
    max_price: float | None,
) -> list[dict]:
    brand_set = {b.lower() for b in brands if b}
    category_set = {c.lower() for c in categories if c}
    processor_terms = [p.lower() for p in processors if p]

    filtered = []
    for item in products:
        if brand_set and item["brand"].lower() not in brand_set:
            continue
        if category_set and item["category"].lower() not in category_set:
            continue
        if processor_terms:
            cpu_text = item["processor"].lower()
            if not any(term in cpu_text for term in processor_terms):
                continue
        if min_price is not None and item["price"] < min_price:
            continue
        if max_price is not None and item["price"] > max_price:
            continue
        filtered.append(item)
    return filtered


def _parse_optional_float(raw: str | None) -> float | None:
    if not raw or not raw.strip():
        return None
    try:
        val = float(raw)
        return val if val >= 0 else None
    except ValueError:
        return None


def register_page_routes(app: Flask) -> None:
    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/api/health")
    def api_health():
        return jsonify({"service": "ShopSage AI", "status": "running"}), 200

    @app.get("/search")
    def search():
        query = request.args.get("q", "").strip()
        selected_brands = request.args.getlist("brand")
        selected_categories = request.args.getlist("category")
        selected_processors = request.args.getlist("processor")
        min_price = _parse_optional_float(request.args.get("min_price"))
        max_price = _parse_optional_float(request.args.get("max_price"))
        sort_by = request.args.get("sort", "featured").strip()

        all_products = _load_all_template_products()
        by_id = {p["id"]: p for p in all_products}

        if query:
            rec_payload = get_recommendations(query=query, top_k=20, method="tfidf")
            ranked = []
            for rec_item in rec_payload.get("results", []):
                db_id = rec_item.get("db_id")
                if db_id in by_id:
                    entry = dict(by_id[db_id])
                    entry["explanation"] = rec_item.get("explanation", "")
                    ranked.append(entry)
            products = ranked
        else:
            products = all_products

        products = _filter_products(
            products=products,
            brands=selected_brands,
            categories=selected_categories,
            processors=selected_processors,
            min_price=min_price,
            max_price=max_price,
        )

        if sort_by == "price_low":
            products = sorted(products, key=lambda p: p["price"])
        elif sort_by == "price_high":
            products = sorted(products, key=lambda p: p["price"], reverse=True)
        elif sort_by == "name":
            products = sorted(products, key=lambda p: p["name"].lower())

        meta = get_categories_and_brands()
        return render_template(
            "search.html",
            products=products,
            available_brands=meta["brands"],
            available_categories=meta["categories"],
        )

    @app.get("/product/<int:product_id>")
    def product_detail(product_id: int):
        product = get_product_by_id(product_id)
        if product is None:
            abort(404)
        return render_template("product.html", product=_to_template_product(product))

    @app.get("/comparison")
    def comparison():
        raw_ids = request.args.get("ids", "").strip()
        products = []
        if raw_ids:
            seen = set()
            for part in raw_ids.split(","):
                part = part.strip()
                if not part.isdigit():
                    continue
                pid = int(part)
                if pid in seen:
                    continue
                seen.add(pid)
                product = get_product_by_id(pid)
                if product is not None:
                    products.append(_to_template_product(product))
        return render_template("comparison.html", products=products)

    @app.get("/reviews")
    def reviews():
        return render_template("reviews.html")

    @app.get("/about")
    def about():
        return render_template("about.html")

    @app.get("/admin/login")
    def admin_login():
        return render_template("admin_login.html")

    @app.get("/admin")
    def admin_dashboard():
        return render_template("admin_dashboard.html")
