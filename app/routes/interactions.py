import secrets
from flask import Blueprint, jsonify, request, session
from app.services.interaction_service import (
    ALLOWED_FEEDBACK_TYPES,
    ALLOWED_PREFERENCE_TYPES,
    clear_preferences,
    get_preferences,
    record_feedback,
    save_preferences,
)

interactions_bp = Blueprint("interactions", __name__, url_prefix="/api")

NUMERIC_PREFERENCES = {"min_price", "max_price", "target_budget"}
PRIVACY_NOTICE = (
    "Preferences are stored only for your current browser session to personalise results. "
    "No personal account data is collected, and you can clear your session anytime."
)


def get_or_create_session_id() -> str:
    sid = session.get("shopsage_session_id")
    if not sid:
        sid = secrets.token_hex(16)
        session["shopsage_session_id"] = sid
    return sid


@interactions_bp.get("/preferences")
def read_preferences():
    sid = session.get("shopsage_session_id")
    prefs = get_preferences(sid) if sid else {}
    return jsonify({
        "preferences": prefs,
        "notice": PRIVACY_NOTICE,
    }), 200


@interactions_bp.post("/preferences")
def update_preferences():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "JSON object body is required"}), 400

    unknown_keys = [k for k in body.keys() if k not in ALLOWED_PREFERENCE_TYPES]
    if unknown_keys:
        return jsonify({
            "error": f"Unsupported preference field(s): {', '.join(unknown_keys)}"
        }), 400

    cleaned: dict[str, str] = {}
    for key, val in body.items():
        text = "" if val is None else str(val).strip()
        if key in NUMERIC_PREFERENCES and text:
            try:
                num = float(text)
            except ValueError:
                return jsonify({"error": f"{key} must be a valid number"}), 400
            if num < 0:
                return jsonify({"error": f"{key} cannot be negative"}), 400
            text = str(round(num, 2))
        cleaned[key] = text

    sid = get_or_create_session_id()
    prefs = save_preferences(sid, cleaned)
    return jsonify({
        "preferences": prefs,
        "notice": PRIVACY_NOTICE,
    }), 200


@interactions_bp.delete("/preferences")
def reset_preferences():
    sid = session.get("shopsage_session_id")
    removed = clear_preferences(sid) if sid else 0
    return jsonify({
        "cleared": removed,
        "preferences": {},
    }), 200


@interactions_bp.post("/feedback")
def submit_feedback():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "JSON object body is required"}), 400

    raw_product_id = body.get("product_id")
    feedback_type = str(body.get("feedback_type") or "").strip().lower()

    try:
        product_id = int(raw_product_id)
    except (TypeError, ValueError):
        return jsonify({"error": "product_id must be a valid integer"}), 400

    if feedback_type not in ALLOWED_FEEDBACK_TYPES:
        return jsonify({
            "error": f"feedback_type must be one of: {', '.join(sorted(ALLOWED_FEEDBACK_TYPES))}"
        }), 400

    sid = get_or_create_session_id()
    saved = record_feedback(sid, product_id, feedback_type)
    if saved is None:
        return jsonify({"error": "Product not found"}), 404

    return jsonify(saved), 201
