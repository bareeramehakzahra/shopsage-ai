from functools import wraps
from flask import Blueprint, jsonify, request, session
from app.services.admin_service import (
    authenticate_admin,
    create_product_admin,
    get_admin_logs,
    get_data_quality_report,
    get_system_model_info,
    import_csv_text,
    list_all_products_admin,
    log_admin_action,
    set_product_active,
    update_product_admin,
    validate_product_payload,
)
from app.services.interaction_service import get_feedback_summary

admin_bp = Blueprint("admin_api", __name__, url_prefix="/api")


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin_id"):
            return jsonify({"error": "Administrator authentication required"}), 401
        return fn(*args, **kwargs)
    return wrapper


@admin_bp.get("/system/info")
def system_info():
    return jsonify(get_system_model_info()), 200


@admin_bp.post("/admin/login")
def admin_login_api():
    body = request.get_json(silent=True) or {}
    username = body.get("username") or body.get("email") or ""
    password = body.get("password") or ""

    admin = authenticate_admin(username, password)
    if admin is None:
        return jsonify({"error": "Invalid administrator credentials"}), 401

    session["admin_id"] = admin["id"]
    session["admin_username"] = admin["username"]
    log_admin_action(admin["id"], "Admin signed in")
    return jsonify({"admin": admin}), 200


@admin_bp.post("/admin/logout")
@admin_required
def admin_logout_api():
    admin_id = session.get("admin_id")
    log_admin_action(admin_id, "Admin signed out")
    session.pop("admin_id", None)
    session.pop("admin_username", None)
    return jsonify({"status": "logged_out"}), 200


@admin_bp.get("/admin/me")
@admin_required
def admin_me_api():
    return jsonify({
        "id": session.get("admin_id"),
        "username": session.get("admin_username"),
        "role": "admin",
    }), 200


@admin_bp.get("/admin/products")
@admin_required
def admin_list_products():
    items = list_all_products_admin()
    return jsonify({"items": items, "total": len(items)}), 200


@admin_bp.post("/admin/products")
@admin_required
def admin_create_product():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "JSON object body is required"}), 400
    cleaned, err = validate_product_payload(body)
    if err:
        return jsonify({"error": err}), 400
    created = create_product_admin(cleaned, session.get("admin_id"))
    return jsonify(created), 201


@admin_bp.put("/admin/products/<int:product_id>")
@admin_required
def admin_update_product(product_id: int):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "JSON object body is required"}), 400
    cleaned, err = validate_product_payload(body)
    if err:
        return jsonify({"error": err}), 400
    updated = update_product_admin(product_id, cleaned, session.get("admin_id"))
    if updated is None:
        return jsonify({"error": "Product not found"}), 404
    return jsonify(updated), 200


@admin_bp.delete("/admin/products/<int:product_id>")
@admin_required
def admin_deactivate_product(product_id: int):
    ok = set_product_active(product_id, 0, session.get("admin_id"))
    if not ok:
        return jsonify({"error": "Product not found"}), 404
    return jsonify({"id": product_id, "is_active": 0}), 200


@admin_bp.post("/admin/products/<int:product_id>/activate")
@admin_required
def admin_activate_product(product_id: int):
    ok = set_product_active(product_id, 1, session.get("admin_id"))
    if not ok:
        return jsonify({"error": "Product not found"}), 404
    return jsonify({"id": product_id, "is_active": 1}), 200


@admin_bp.post("/admin/import")
@admin_required
def admin_import_csv():
    if "file" in request.files:
        uploaded = request.files["file"]
        if not uploaded.filename:
            return jsonify({"error": "Uploaded file has no filename"}), 400
        try:
            csv_text = uploaded.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            return jsonify({"error": "CSV file must be UTF-8 encoded"}), 400
        report = import_csv_text(uploaded.filename, csv_text, session.get("admin_id"))
        return jsonify(report), 200

    body = request.get_json(silent=True)
    if isinstance(body, dict) and body.get("csv_text"):
        filename = str(body.get("filename") or "uploaded.csv").strip()
        report = import_csv_text(filename, str(body["csv_text"]), session.get("admin_id"))
        return jsonify(report), 200

    return jsonify({"error": "Provide a CSV file upload ('file') or JSON with 'csv_text'"}), 400


@admin_bp.get("/admin/quality")
@admin_required
def admin_quality():
    return jsonify(get_data_quality_report()), 200


@admin_bp.get("/admin/feedback")
@admin_required
def admin_feedback():
    return jsonify(get_feedback_summary()), 200


@admin_bp.get("/admin/logs")
@admin_required
def admin_logs():
    logs = get_admin_logs()
    return jsonify({"items": logs, "total": len(logs)}), 200
