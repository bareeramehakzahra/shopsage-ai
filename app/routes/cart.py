from flask import Blueprint, jsonify, request, session
from app.routes.interactions import get_or_create_session_id
from app.services.cart_service import (
    MAX_ITEM_QUANTITY,
    add_to_cart,
    clear_cart,
    create_order_from_cart,
    get_cart,
    get_order_by_number,
    list_orders_for_session,
    remove_from_cart,
    update_cart_item,
    validate_checkout_payload,
)

cart_bp = Blueprint("cart_api", __name__, url_prefix="/api")


def _parse_int(value, field_name: str) -> tuple[int | None, str | None]:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None, f"{field_name} must be a valid integer"
    return parsed, None


@cart_bp.get("/cart")
def read_cart():
    sid = session.get("shopsage_session_id")
    return jsonify(get_cart(sid)), 200


@cart_bp.post("/cart/items")
def add_cart_item():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "JSON object body is required"}), 400

    product_id, err = _parse_int(body.get("product_id"), "product_id")
    if err or product_id is None or product_id < 1:
        return jsonify({"error": "product_id must be a positive integer"}), 400

    raw_qty = body.get("quantity", 1)
    quantity, err = _parse_int(raw_qty, "quantity")
    if err or quantity is None or quantity < 1 or quantity > MAX_ITEM_QUANTITY:
        return jsonify({"error": f"quantity must be between 1 and {MAX_ITEM_QUANTITY}"}), 400

    sid = get_or_create_session_id()
    cart = add_to_cart(sid, product_id, quantity)
    if cart is None:
        return jsonify({"error": "Product not found"}), 404

    return jsonify(cart), 201


@cart_bp.route("/cart/items/<int:product_id>", methods=["PATCH", "PUT"])
def modify_cart_item(product_id: int):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "JSON object body is required"}), 400

    quantity, err = _parse_int(body.get("quantity"), "quantity")
    if err or quantity is None or quantity < 0 or quantity > MAX_ITEM_QUANTITY:
        return jsonify({"error": f"quantity must be between 0 and {MAX_ITEM_QUANTITY}"}), 400

    sid = session.get("shopsage_session_id")
    if not sid:
        return jsonify({"error": "Cart item not found"}), 404

    cart = update_cart_item(sid, product_id, quantity)
    if cart is None:
        return jsonify({"error": "Cart item not found"}), 404

    return jsonify(cart), 200


@cart_bp.delete("/cart/items/<int:product_id>")
def delete_cart_item(product_id: int):
    sid = session.get("shopsage_session_id")
    cart = remove_from_cart(sid, product_id) if sid else get_cart(None)
    return jsonify(cart), 200


@cart_bp.delete("/cart")
def empty_cart():
    sid = session.get("shopsage_session_id")
    cart = clear_cart(sid) if sid else get_cart(None)
    return jsonify(cart), 200


@cart_bp.post("/checkout")
def submit_checkout_api():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "JSON object body is required"}), 400

    cleaned, err = validate_checkout_payload(body)
    if err or cleaned is None:
        return jsonify({"error": err}), 400

    sid = session.get("shopsage_session_id")
    if not sid:
        return jsonify({"error": "Your cart is empty. Add a laptop before checking out."}), 400

    order, err = create_order_from_cart(sid, cleaned)
    if err or order is None:
        return jsonify({"error": err}), 400

    return jsonify({"order": order}), 201


@cart_bp.get("/orders")
def list_orders_api():
    sid = session.get("shopsage_session_id")
    orders = list_orders_for_session(sid)
    return jsonify({"items": orders, "total": len(orders)}), 200


@cart_bp.get("/orders/<string:order_number>")
def get_order_api(order_number: str):
    sid = session.get("shopsage_session_id")
    if not sid:
        return jsonify({"error": "Order not found"}), 404
    order = get_order_by_number(order_number, session_id=sid)
    if order is None:
        return jsonify({"error": "Order not found"}), 404
    return jsonify(order), 200
