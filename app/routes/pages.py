import re
from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for
from app.routes.interactions import get_or_create_session_id
from app.services.admin_service import (
    authenticate_admin,
    get_admin_logs,
    get_data_quality_report,
    get_system_model_info,
    import_csv_text,
    list_all_products_admin,
    log_admin_action,
)
from app.services.cart_service import (
    ALLOWED_PAYMENT_METHODS,
    create_order_from_cart,
    get_cart,
    get_order_by_number,
    list_orders_for_session,
    validate_checkout_payload,
)
from app.services.interaction_service import get_feedback_summary, get_preferences
from app.services.product_service import get_categories_and_brands, get_product_by_id
from app.services.recommendation_service import get_recommendations
from app.services.review_service import get_review_summary, list_reviewed_products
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
    fallback_image = CATEGORY_IMAGES.get(category.lower(), "/static/images/notebook.jpg")
    image_url = product.get("image") or fallback_image
    return {
        "id": product["id"],
        "name": product["title"],
        "brand": product.get("brand") or "",
        "category": category,
        "description": product.get("description") or "",
        "price": product.get("price") or 0.0,
        "currency": product.get("currency") or "EUR",
        "image_url": image_url,
        "fallback_image": fallback_image,
        "product_code": attrs.get("Product Code") or "",
        "processor": attrs.get("CPU") or "",
        "ram": attrs.get("RAM") or "",
        "storage": attrs.get("Storage") or "",
        "gpu": attrs.get("GPU") or "",
        "screen": attrs.get("Screen Size") or "",
        "screen_resolution": attrs.get("Screen Resolution") or "",
        "os": attrs.get("OS") or "",
        "weight": attrs.get("Weight") or "",
        "review_count": product.get("review_count") or 0,
        "avg_rating": product.get("avg_rating"),
        "source": product.get("source") or "",
        "updated_at": product.get("updated_at") or "",
        "explanation": explanation or "",
        "budget_note": "",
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


def _extract_ram_gb(ram_text: str | None) -> int | None:
    if not ram_text:
        return None
    m = re.match(r"(\d+)", str(ram_text).strip())
    return int(m.group(1)) if m else None


def _filter_products(
    products: list[dict],
    brands: list[str],
    categories: list[str],
    processors: list[str],
    min_ram_gb: int | None,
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
        if min_ram_gb is not None:
            item_ram = _extract_ram_gb(item.get("ram"))
            if item_ram is None or item_ram < min_ram_gb:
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
        sid = session.get("shopsage_session_id")
        saved_prefs = get_preferences(sid) if sid else {}

        query = request.args.get("q", "").strip()
        selected_brands = request.args.getlist("brand")
        selected_categories = request.args.getlist("category")
        selected_processors = request.args.getlist("processor")
        selected_ram = request.args.get("ram", "").strip()
        selected_use_case = request.args.get("use_case", "").strip()
        min_price = _parse_optional_float(request.args.get("min_price"))
        max_price = _parse_optional_float(request.args.get("max_price"))
        target_budget = _parse_optional_float(request.args.get("target_budget"))
        sort_by = request.args.get("sort", "featured").strip()
        ignore_prefs = request.args.get("ignore_prefs", "") == "1"

        using_saved_prefs = False
        has_explicit_filters = any([
            selected_brands,
            selected_categories,
            selected_processors,
            selected_ram,
            selected_use_case,
            min_price is not None,
            max_price is not None,
            target_budget is not None,
        ])

        if not ignore_prefs and not has_explicit_filters and saved_prefs:
            using_saved_prefs = True
            if saved_prefs.get("brand"):
                selected_brands = [saved_prefs["brand"]]
            if saved_prefs.get("category"):
                selected_categories = [saved_prefs["category"]]
            if saved_prefs.get("ram"):
                selected_ram = saved_prefs["ram"]
            if saved_prefs.get("use_case"):
                selected_use_case = saved_prefs["use_case"]
            if saved_prefs.get("min_price"):
                min_price = _parse_optional_float(saved_prefs["min_price"])
            if saved_prefs.get("max_price"):
                max_price = _parse_optional_float(saved_prefs["max_price"])
            if saved_prefs.get("target_budget"):
                target_budget = _parse_optional_float(saved_prefs["target_budget"])

        all_products = _load_all_template_products()
        by_id = {p["id"]: p for p in all_products}

        effective_query = query
        if selected_use_case and selected_use_case.lower() not in query.lower():
            effective_query = f"{query} {selected_use_case}".strip()

        search_message = ""
        filters_applied: list[str] = []
        fallback_options: list[dict] = []

        if effective_query:
            rec_payload = get_recommendations(query=effective_query, top_k=20, method="tfidf")
            search_message = rec_payload.get("message", "")
            filters_applied = rec_payload.get("filters_applied", [])
            ranked = []
            for rec_item in rec_payload.get("results", []):
                db_id = rec_item.get("db_id")
                if db_id in by_id:
                    entry = dict(by_id[db_id])
                    entry["explanation"] = rec_item.get("explanation", "")
                    ranked.append(entry)
            for fb in rec_payload.get("fallback_options", []):
                db_id = fb.get("db_id")
                if db_id in by_id:
                    fb_entry = dict(by_id[db_id])
                    fb_entry["reason"] = fb.get("reason", "")
                    fallback_options.append(fb_entry)
            products = ranked
        else:
            products = [dict(p) for p in all_products]

        pre_filter_count = len(products)
        min_ram_gb = _extract_ram_gb(selected_ram)
        products = _filter_products(
            products=products,
            brands=selected_brands,
            categories=selected_categories,
            processors=selected_processors,
            min_ram_gb=min_ram_gb,
            min_price=min_price,
            max_price=max_price,
        )
        if pre_filter_count > 0 and len(products) == 0:
            search_message = (
                "No products matched both your search and the active sidebar filters. "
                "Try clearing or relaxing one of the filters."
            )

        if target_budget is not None:
            for item in products:
                diff = item["price"] - target_budget
                if diff <= 0:
                    item["budget_note"] = f"Within your {item['currency']} {target_budget:,.0f} budget"
                else:
                    item["budget_note"] = f"{item['currency']} {diff:,.0f} above your {item['currency']} {target_budget:,.0f} budget"
            if sort_by == "featured":
                products = sorted(
                    products,
                    key=lambda p: (0 if p["price"] <= target_budget else 1, abs(p["price"] - target_budget)),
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
            saved_prefs=saved_prefs,
            using_saved_prefs=using_saved_prefs,
            selected_brands=selected_brands,
            selected_categories=selected_categories,
            selected_processors=selected_processors,
            selected_ram=selected_ram,
            selected_use_case=selected_use_case,
            active_min_price=min_price,
            active_max_price=max_price,
            active_target_budget=target_budget,
            search_message=search_message,
            filters_applied=filters_applied,
            fallback_options=fallback_options,
        )

    @app.get("/product/<int:product_id>")
    def product_detail(product_id: int):
        product = get_product_by_id(product_id)
        if product is None:
            abort(404)
        template_product = _to_template_product(product)
        related_products = [
            item
            for item in _load_all_template_products()
            if item["id"] != product_id
            and item["category"].lower() == (template_product["category"] or "").lower()
        ][:3]
        return render_template(
            "product.html",
            product=template_product,
            related_products=related_products,
            review_summary=get_review_summary(product_id=product_id),
        )

    @app.get("/cart")
    def cart_page():
        sid = session.get("shopsage_session_id")
        cart = get_cart(sid)
        return render_template("cart.html", cart=cart)

    @app.route("/checkout", methods=["GET", "POST"])
    def checkout_page():
        sid = session.get("shopsage_session_id")
        cart = get_cart(sid)
        error = None
        form_data: dict[str, str] = {}

        if request.method == "POST":
            form_data = {
                "customer_name": request.form.get("customer_name", ""),
                "customer_email": request.form.get("customer_email", ""),
                "customer_phone": request.form.get("customer_phone", ""),
                "shipping_address": request.form.get("shipping_address", ""),
                "city": request.form.get("city", ""),
                "postal_code": request.form.get("postal_code", ""),
                "country": request.form.get("country", "International"),
                "payment_method": request.form.get("payment_method", "cash_on_delivery"),
                "order_notes": request.form.get("order_notes", ""),
            }
            cleaned, err = validate_checkout_payload(form_data)
            if err or cleaned is None:
                error = err
            else:
                active_sid = get_or_create_session_id()
                order, order_err = create_order_from_cart(active_sid, cleaned)
                if order_err or order is None:
                    error = order_err
                else:
                    return redirect(url_for("order_confirmation", order_number=order["order_number"]))

        return render_template(
            "checkout.html",
            cart=cart,
            payment_methods=ALLOWED_PAYMENT_METHODS,
            error=error,
            form_data=form_data,
        )

    @app.get("/order/<string:order_number>")
    def order_confirmation(order_number: str):
        sid = session.get("shopsage_session_id")
        if not sid:
            abort(404)
        order = get_order_by_number(order_number, session_id=sid)
        if order is None:
            abort(404)
        return render_template("order_confirmation.html", order=order)

    @app.get("/orders")
    def orders_page():
        sid = session.get("shopsage_session_id")
        orders = list_orders_for_session(sid)
        return render_template("orders.html", orders=orders)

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
        raw_pid = request.args.get("product_id", "").strip()
        selected_product_id = int(raw_pid) if raw_pid.isdigit() else None
        summary = get_review_summary(product_id=selected_product_id)
        reviewed_products = list_reviewed_products()
        return render_template(
            "reviews.html",
            summary=summary,
            reviewed_products=reviewed_products,
            selected_product_id=selected_product_id,
        )

    @app.get("/about")
    def about():
        return render_template("about.html")

    @app.route("/admin/login", methods=["GET", "POST"])
    def admin_login():
        if session.get("admin_id"):
            return redirect(url_for("admin_dashboard"))
        error = None
        if request.method == "POST":
            identifier = request.form.get("username") or request.form.get("email") or ""
            password = request.form.get("password") or ""
            admin = authenticate_admin(identifier, password)
            if admin is None:
                error = "Invalid administrator username or password."
            else:
                session["admin_id"] = admin["id"]
                session["admin_username"] = admin["username"]
                log_admin_action(admin["id"], "Admin signed in via web portal")
                return redirect(url_for("admin_dashboard"))
        return render_template("admin_login.html", error=error)

    @app.get("/admin/logout")
    def admin_logout():
        admin_id = session.get("admin_id")
        if admin_id:
            log_admin_action(admin_id, "Admin signed out via web portal")
        session.pop("admin_id", None)
        session.pop("admin_username", None)
        return redirect(url_for("admin_login"))

    @app.get("/admin")
    def admin_dashboard():
        if not session.get("admin_id"):
            return redirect(url_for("admin_login"))
        return render_template(
            "admin_dashboard.html",
            quality=get_data_quality_report(),
            system_info=get_system_model_info(),
            feedback=get_feedback_summary(),
        )

    @app.get("/admin/catalogue")
    def admin_catalogue():
        if not session.get("admin_id"):
            return redirect(url_for("admin_login"))
        return render_template(
            "admin_catalogue.html",
            products=list_all_products_admin(),
        )

    @app.route("/admin/import", methods=["GET", "POST"])
    def admin_import():
        if not session.get("admin_id"):
            return redirect(url_for("admin_login"))
        report = None
        error = None
        if request.method == "POST":
            uploaded = request.files.get("file")
            if not uploaded or not uploaded.filename:
                error = "Please select a CSV file to upload."
            else:
                try:
                    csv_text = uploaded.read().decode("utf-8-sig")
                    report = import_csv_text(uploaded.filename, csv_text, session.get("admin_id"))
                except UnicodeDecodeError:
                    error = "CSV file must be UTF-8 encoded."
        quality = get_data_quality_report()
        return render_template(
            "admin_import.html",
            report=report,
            error=error,
            import_history=quality["import_history"],
        )

    @app.get("/admin/quality")
    def admin_quality():
        if not session.get("admin_id"):
            return redirect(url_for("admin_login"))
        return render_template("admin_quality.html", quality=get_data_quality_report())

    @app.get("/admin/feedback")
    def admin_feedback():
        if not session.get("admin_id"):
            return redirect(url_for("admin_login"))
        return render_template("admin_feedback.html", feedback=get_feedback_summary())

    @app.get("/admin/model")
    def admin_model():
        if not session.get("admin_id"):
            return redirect(url_for("admin_login"))
        return render_template("admin_model.html", system_info=get_system_model_info())

    @app.get("/admin/activity")
    def admin_activity():
        if not session.get("admin_id"):
            return redirect(url_for("admin_login"))
        return render_template("admin_activity.html", logs=get_admin_logs())
