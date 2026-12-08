from flask import Blueprint, jsonify, request
from app.services.recommendation_service import get_recommendations

recommendations_bp = Blueprint("recommendations", __name__, url_prefix="/api")

ALLOWED_METHODS = {"tfidf", "baseline"}


@recommendations_bp.route("/recommendations", methods=["GET", "POST"])
def recommend_products():
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        query = (body.get("query") or body.get("q") or "").strip()
        raw_top_k = body.get("top_k", 5)
        method = str(body.get("method", "tfidf")).strip().lower()
        compare = bool(body.get("compare", False))
    else:
        query = (request.args.get("query") or request.args.get("q") or "").strip()
        raw_top_k = request.args.get("top_k", "5")
        method = request.args.get("method", "tfidf").strip().lower()
        compare = request.args.get("compare", "false").strip().lower() in ("1", "true", "yes")

    if not query:
        return jsonify({"error": "Query parameter 'q' or 'query' is required"}), 400

    try:
        top_k = int(raw_top_k)
    except (TypeError, ValueError):
        return jsonify({"error": "top_k must be a valid integer"}), 400

    if top_k < 1 or top_k > 20:
        return jsonify({"error": "top_k must be between 1 and 20"}), 400

    if not compare and method not in ALLOWED_METHODS:
        return jsonify({"error": "method must be 'tfidf' or 'baseline'"}), 400

    try:
        result = get_recommendations(
            query=query,
            top_k=top_k,
            method=method,
            compare=compare,
        )
    except FileNotFoundError:
        return jsonify({"error": "Recommendation dataset is not available"}), 503

    return jsonify(result), 200
