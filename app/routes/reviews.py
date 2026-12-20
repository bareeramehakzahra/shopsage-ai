from flask import Blueprint, jsonify, request
from app.services.product_service import get_product_by_id
from app.services.review_service import get_review_summary

reviews_bp = Blueprint("reviews_api", __name__, url_prefix="/api")


@reviews_bp.get("/reviews/summary")
def reviews_summary_api():
    raw_pid = (request.args.get("product_id") or "").strip()
    product_id = None
    if raw_pid:
        if not raw_pid.isdigit():
            return jsonify({"error": "product_id must be a positive integer"}), 400
        product_id = int(raw_pid)
        if get_product_by_id(product_id) is None:
            return jsonify({"error": "Product not found"}), 404

    return jsonify(get_review_summary(product_id=product_id)), 200


@reviews_bp.get("/products/<int:product_id>/reviews")
def product_reviews_api(product_id: int):
    if get_product_by_id(product_id) is None:
        return jsonify({"error": "Product not found"}), 404
    return jsonify(get_review_summary(product_id=product_id)), 200
