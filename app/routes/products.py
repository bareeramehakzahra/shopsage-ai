from flask import Blueprint, jsonify, request
from app.services.product_service import (
    SORT_OPTIONS,
    compare_products,
    get_categories_and_brands,
    get_product_by_id,
    list_products,
)

products_bp = Blueprint("products", __name__, url_prefix="/api")


def _parse_float(value: str | None, field_name: str) -> tuple[float | None, str | None]:
    if value is None or value.strip() == "":
        return None, None
    try:
        parsed = float(value)
    except ValueError:
        return None, f"{field_name} must be a valid number"
    if parsed < 0:
        return None, f"{field_name} cannot be negative"
    return parsed, None


def _parse_positive_int(
    value: str | None, default: int, field_name: str, max_value: int | None = None
) -> tuple[int | None, str | None]:
    if value is None or value.strip() == "":
        return default, None
    try:
        parsed = int(value)
    except ValueError:
        return None, f"{field_name} must be a valid integer"
    if parsed < 1:
        return None, f"{field_name} must be at least 1"
    if max_value is not None and parsed > max_value:
        parsed = max_value
    return parsed, None


@products_bp.get("/products")
def get_products():
    search = request.args.get("search") or request.args.get("q")
    category = request.args.get("category")
    brand = request.args.get("brand")
    sort_by = request.args.get("sort", "newest").strip()

    if sort_by not in SORT_OPTIONS:
        return jsonify({
            "error": f"Invalid sort option. Allowed values: {', '.join(SORT_OPTIONS.keys())}"
        }), 400

    min_price, err = _parse_float(request.args.get("min_price"), "min_price")
    if err:
        return jsonify({"error": err}), 400

    max_price, err = _parse_float(request.args.get("max_price"), "max_price")
    if err:
        return jsonify({"error": err}), 400

    if min_price is not None and max_price is not None and min_price > max_price:
        return jsonify({"error": "min_price cannot be greater than max_price"}), 400

    page, err = _parse_positive_int(request.args.get("page"), 1, "page")
    if err:
        return jsonify({"error": err}), 400

    limit, err = _parse_positive_int(request.args.get("limit"), 20, "limit", max_value=100)
    if err:
        return jsonify({"error": err}), 400

    result = list_products(
        search=search,
        category=category,
        brand=brand,
        min_price=min_price,
        max_price=max_price,
        sort_by=sort_by,
        page=page,
        limit=limit,
    )
    return jsonify(result), 200


@products_bp.get("/products/compare")
def compare_product_items():
    raw_ids = request.args.get("ids", "").strip()
    if not raw_ids:
        return jsonify({"error": "Query parameter 'ids' is required (e.g. ids=1,2)"}), 400

    parts = [part.strip() for part in raw_ids.split(",") if part.strip()]
    try:
        product_ids = [int(part) for part in parts]
    except ValueError:
        return jsonify({"error": "All product ids must be valid integers"}), 400

    unique_ids = list(dict.fromkeys(product_ids))
    if len(unique_ids) < 2:
        return jsonify({"error": "Provide at least 2 distinct product ids to compare"}), 400
    if len(unique_ids) > 5:
        return jsonify({"error": "You can compare up to 5 products at a time"}), 400

    result = compare_products(unique_ids)
    if len(result["products"]) < 2:
        return jsonify({
            "error": "At least 2 valid active products are required for comparison",
            "missing_ids": result["missing_ids"],
        }), 404

    return jsonify(result), 200


@products_bp.get("/products/<int:product_id>")
def get_product(product_id: int):
    product = get_product_by_id(product_id)
    if product is None:
        return jsonify({"error": "Product not found"}), 404
    return jsonify(product), 200


@products_bp.get("/categories")
def get_categories():
    data = get_categories_and_brands()
    return jsonify(data), 200
