import os
from flask import Flask, jsonify, session
from flask_cors import CORS
from config.settings import BASE_DIR, Config
from database.db import get_connection, init_db
from app.routes.admin import admin_bp
from app.routes.cart import cart_bp
from app.routes.interactions import interactions_bp
from app.routes.pages import register_page_routes
from app.routes.products import products_bp
from app.routes.recommendations import recommendations_bp
from app.routes.reviews import reviews_bp
from app.services.cart_service import get_cart_item_count
from app.services.recommendation_service import invalidate_recommender_cache


def ensure_initial_data() -> None:
    """Seed products and demo reviews automatically on a fresh database."""
    with get_connection() as conn:
        product_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        review_count = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]

    products_csv = BASE_DIR / "data" / "processed" / "shopsage_products_clean.csv"
    reviews_csv = BASE_DIR / "data" / "processed" / "shopsage_reviews_synthetic.csv"

    seeded = False
    if product_count == 0 and products_csv.exists():
        from scripts.import_products_csv import import_products_from_csv
        import_products_from_csv(products_csv, clear_seed=False)
        seeded = True

    if review_count == 0 and reviews_csv.exists():
        from scripts.import_reviews_csv import import_reviews_from_csv
        import_reviews_from_csv(reviews_csv)
        seeded = True

    if seeded:
        invalidate_recommender_cache()


def create_app(auto_seed: bool | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    CORS(app)

    init_db()
    should_seed = (not os.getenv("PYTEST_CURRENT_TEST")) if auto_seed is None else auto_seed
    if should_seed:
        ensure_initial_data()

    register_page_routes(app)
    app.register_blueprint(products_bp)
    app.register_blueprint(recommendations_bp)
    app.register_blueprint(interactions_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(reviews_bp)
    app.register_blueprint(admin_bp)

    @app.context_processor
    def inject_cart_summary():
        sid = session.get("shopsage_session_id")
        return {"cart_count": get_cart_item_count(sid)}

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({"error": "Internal server error"}), 500

    return app