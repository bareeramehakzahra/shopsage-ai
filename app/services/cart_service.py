from datetime import datetime, timezone
import re
import secrets
from typing import Any
from database.db import get_connection

MAX_ITEM_QUANTITY = 20
FREE_SHIPPING_THRESHOLD = 1000.0
FLAT_SHIPPING_FEE = 25.0

ALLOWED_PAYMENT_METHODS = {
    "demo_card": "Simulated Card (Demo)",
    "cash_on_delivery": "Cash on Delivery (Demo)",
    "bank_transfer": "Bank Transfer (Demo)",
}

CATEGORY_IMAGES = {
    "gaming": "/static/images/gaming.jpg",
    "ultrabook": "/static/images/ultrabook.jpg",
    "notebook": "/static/images/notebook.jpg",
    "2 in 1 convertible": "/static/images/convertible.jpg",
    "netbook": "/static/images/netbook.jpg",
    "workstation": "/static/images/workstation.jpg",
}

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _calculate_shipping(subtotal: float) -> float:
    """Return flat shipping for non-empty carts below the free-shipping threshold."""
    if subtotal <= 0:
        return 0.0
    if subtotal >= FREE_SHIPPING_THRESHOLD:
        return 0.0
    return FLAT_SHIPPING_FEE


def get_cart(session_id: str | None) -> dict[str, Any]:
    """Load the active cart items and computed totals for a browser session."""
    if not session_id:
        return {
            "items": [],
            "item_count": 0,
            "subtotal": 0.0,
            "shipping_cost": 0.0,
            "free_shipping_threshold": FREE_SHIPPING_THRESHOLD,
            "total_amount": 0.0,
            "currency": "EUR",
        }

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                ci.product_id,
                ci.quantity,
                p.title,
                p.brand,
                p.category,
                p.price,
                p.currency,
                p.image
            FROM cart_items ci
            JOIN products p ON p.id = ci.product_id
            WHERE ci.session_id = ? AND p.is_active = 1
            ORDER BY ci.id ASC
            """,
            (session_id,),
        ).fetchall()

        product_ids = [row["product_id"] for row in rows]
        attrs_by_id: dict[int, dict[str, str]] = {}
        if product_ids:
            placeholders = ",".join("?" for _ in product_ids)
            attr_rows = conn.execute(
                f"""
                SELECT product_id, attribute_name, attribute_value
                FROM product_attributes
                WHERE product_id IN ({placeholders})
                  AND attribute_name IN ('CPU', 'RAM', 'Storage')
                """,
                product_ids,
            ).fetchall()
            for attr in attr_rows:
                attrs_by_id.setdefault(attr["product_id"], {})[attr["attribute_name"]] = attr["attribute_value"]

    items: list[dict[str, Any]] = []
    subtotal = 0.0
    item_count = 0
    currency = "EUR"

    for row in rows:
        qty = int(row["quantity"])
        unit_price = round(float(row["price"]), 2)
        line_total = round(unit_price * qty, 2)
        category = row["category"] or ""
        fallback_image = CATEGORY_IMAGES.get(category.lower(), "/static/images/notebook.jpg")
        attrs = attrs_by_id.get(row["product_id"], {})
        currency = row["currency"] or currency

        items.append({
            "product_id": row["product_id"],
            "title": row["title"],
            "brand": row["brand"] or "",
            "category": category,
            "unit_price": unit_price,
            "quantity": qty,
            "line_total": line_total,
            "currency": row["currency"] or "EUR",
            "image_url": row["image"] or fallback_image,
            "fallback_image": fallback_image,
            "processor": attrs.get("CPU") or "",
            "ram": attrs.get("RAM") or "",
            "storage": attrs.get("Storage") or "",
        })
        subtotal += line_total
        item_count += qty

    subtotal = round(subtotal, 2)
    shipping_cost = _calculate_shipping(subtotal)
    total_amount = round(subtotal + shipping_cost, 2)

    return {
        "items": items,
        "item_count": item_count,
        "subtotal": subtotal,
        "shipping_cost": shipping_cost,
        "free_shipping_threshold": FREE_SHIPPING_THRESHOLD,
        "total_amount": total_amount,
        "currency": currency,
    }


def get_cart_item_count(session_id: str | None) -> int:
    """Return total active item quantity in the session cart."""
    if not session_id:
        return 0
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT COALESCE(SUM(ci.quantity), 0) AS total_qty
            FROM cart_items ci
            JOIN products p ON p.id = ci.product_id
            WHERE ci.session_id = ? AND p.is_active = 1
            """,
            (session_id,),
        ).fetchone()
    return int(row["total_qty"]) if row else 0


def add_to_cart(session_id: str, product_id: int, quantity: int = 1) -> dict[str, Any] | None:
    """Add an active product to the session cart or increment its quantity."""
    with get_connection() as conn:
        product = conn.execute(
            "SELECT id FROM products WHERE id = ? AND is_active = 1",
            (product_id,),
        ).fetchone()
        if product is None:
            return None

        existing = conn.execute(
            "SELECT id, quantity FROM cart_items WHERE session_id = ? AND product_id = ?",
            (session_id, product_id),
        ).fetchone()

        if existing is None:
            capped_qty = min(quantity, MAX_ITEM_QUANTITY)
            conn.execute(
                """
                INSERT INTO cart_items (session_id, product_id, quantity)
                VALUES (?, ?, ?)
                """,
                (session_id, product_id, capped_qty),
            )
        else:
            new_qty = min(int(existing["quantity"]) + quantity, MAX_ITEM_QUANTITY)
            conn.execute(
                """
                UPDATE cart_items
                SET quantity = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (new_qty, existing["id"]),
            )
        conn.commit()

    return get_cart(session_id)


def update_cart_item(session_id: str, product_id: int, quantity: int) -> dict[str, Any] | None:
    """Update a cart item's quantity, or remove it if quantity <= 0."""
    with get_connection() as conn:
        existing = conn.execute(
            """
            SELECT ci.id
            FROM cart_items ci
            JOIN products p ON p.id = ci.product_id
            WHERE ci.session_id = ? AND ci.product_id = ? AND p.is_active = 1
            """,
            (session_id, product_id),
        ).fetchone()
        if existing is None:
            return None

        if quantity <= 0:
            conn.execute("DELETE FROM cart_items WHERE id = ?", (existing["id"],))
        else:
            capped_qty = min(quantity, MAX_ITEM_QUANTITY)
            conn.execute(
                """
                UPDATE cart_items
                SET quantity = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (capped_qty, existing["id"]),
            )
        conn.commit()

    return get_cart(session_id)


def remove_from_cart(session_id: str, product_id: int) -> dict[str, Any]:
    """Remove a product from the session cart and return the updated cart."""
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM cart_items WHERE session_id = ? AND product_id = ?",
            (session_id, product_id),
        )
        conn.commit()
    return get_cart(session_id)


def clear_cart(session_id: str) -> dict[str, Any]:
    """Remove all items from the session cart."""
    with get_connection() as conn:
        conn.execute("DELETE FROM cart_items WHERE session_id = ?", (session_id,))
        conn.commit()
    return get_cart(session_id)


def validate_checkout_payload(data: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """Validate shipping and simulated payment details for checkout."""
    customer_name = str(data.get("customer_name") or "").strip()
    customer_email = str(data.get("customer_email") or "").strip()
    customer_phone = str(data.get("customer_phone") or "").strip()
    shipping_address = str(data.get("shipping_address") or "").strip()
    city = str(data.get("city") or "").strip()
    postal_code = str(data.get("postal_code") or "").strip()
    country = str(data.get("country") or "International").strip() or "International"
    payment_method = str(data.get("payment_method") or "cash_on_delivery").strip().lower()
    order_notes = str(data.get("order_notes") or "").strip()

    if len(customer_name) < 2:
        return None, "Full name is required (at least 2 characters)."
    if not EMAIL_PATTERN.match(customer_email):
        return None, "Please provide a valid email address."
    if len(shipping_address) < 5:
        return None, "Please provide a complete shipping address."
    if len(city) < 2:
        return None, "City is required."
    if payment_method not in ALLOWED_PAYMENT_METHODS:
        return None, (
            "payment_method must be one of: " + ", ".join(sorted(ALLOWED_PAYMENT_METHODS))
        )

    return {
        "customer_name": customer_name,
        "customer_email": customer_email,
        "customer_phone": customer_phone or None,
        "shipping_address": shipping_address,
        "city": city,
        "postal_code": postal_code or None,
        "country": country,
        "payment_method": payment_method,
        "order_notes": order_notes or None,
    }, None


def _generate_order_number() -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    token = secrets.token_hex(3).upper()
    return f"SS-{date_part}-{token}"


def create_order_from_cart(
    session_id: str,
    payload: dict[str, Any],
) -> tuple[dict[str, Any] | None, str | None]:
    """Convert the session's active cart into a confirmed demo order and clear the cart."""
    cart = get_cart(session_id)
    if not cart["items"]:
        return None, "Your cart is empty. Add a laptop before checking out."

    order_number = _generate_order_number()

    with get_connection() as conn:
        while conn.execute(
            "SELECT 1 FROM orders WHERE order_number = ?",
            (order_number,),
        ).fetchone():
            order_number = _generate_order_number()

        cursor = conn.execute(
            """
            INSERT INTO orders (
                order_number,
                session_id,
                customer_name,
                customer_email,
                customer_phone,
                shipping_address,
                city,
                postal_code,
                country,
                payment_method,
                order_notes,
                subtotal,
                shipping_cost,
                total_amount,
                currency,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed')
            """,
            (
                order_number,
                session_id,
                payload["customer_name"],
                payload["customer_email"],
                payload["customer_phone"],
                payload["shipping_address"],
                payload["city"],
                payload["postal_code"],
                payload["country"],
                payload["payment_method"],
                payload["order_notes"],
                cart["subtotal"],
                cart["shipping_cost"],
                cart["total_amount"],
                cart["currency"],
            ),
        )
        order_id = cursor.lastrowid

        for item in cart["items"]:
            conn.execute(
                """
                INSERT INTO order_items (
                    order_id,
                    product_id,
                    product_title,
                    product_brand,
                    unit_price,
                    quantity,
                    line_total,
                    currency
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    item["product_id"],
                    item["title"],
                    item["brand"] or None,
                    item["unit_price"],
                    item["quantity"],
                    item["line_total"],
                    item["currency"],
                ),
            )

        conn.execute("DELETE FROM cart_items WHERE session_id = ?", (session_id,))
        conn.commit()

    order = get_order_by_number(order_number, session_id=session_id)
    return order, None


def _hydrate_order(row: Any, item_rows: list[Any]) -> dict[str, Any]:
    order = dict(row)
    order["payment_method_label"] = ALLOWED_PAYMENT_METHODS.get(
        order.get("payment_method", ""),
        order.get("payment_method", ""),
    )
    order["items"] = [dict(item) for item in item_rows]
    order["item_count"] = sum(int(item["quantity"]) for item in order["items"])
    return order


def get_order_by_number(order_number: str, session_id: str | None = None) -> dict[str, Any] | None:
    """Fetch a single order and its line items, scoped to session_id when provided."""
    clean_num = (order_number or "").strip()
    if not clean_num:
        return None

    with get_connection() as conn:
        if session_id is not None:
            row = conn.execute(
                "SELECT * FROM orders WHERE order_number = ? AND session_id = ?",
                (clean_num, session_id),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM orders WHERE order_number = ?",
                (clean_num,),
            ).fetchone()

        if row is None:
            return None

        item_rows = conn.execute(
            "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC",
            (row["id"],),
        ).fetchall()

    return _hydrate_order(row, item_rows)


def list_orders_for_session(session_id: str | None) -> list[dict[str, Any]]:
    """Return all demo orders placed in the current browser session."""
    if not session_id:
        return []

    with get_connection() as conn:
        order_rows = conn.execute(
            "SELECT * FROM orders WHERE session_id = ? ORDER BY id DESC",
            (session_id,),
        ).fetchall()
        if not order_rows:
            return []

        order_ids = [row["id"] for row in order_rows]
        placeholders = ",".join("?" for _ in order_ids)
        item_rows = conn.execute(
            f"SELECT * FROM order_items WHERE order_id IN ({placeholders}) ORDER BY id ASC",
            order_ids,
        ).fetchall()

    items_by_order: dict[int, list[Any]] = {}
    for item in item_rows:
        items_by_order.setdefault(item["order_id"], []).append(item)

    return [_hydrate_order(row, items_by_order.get(row["id"], [])) for row in order_rows]
