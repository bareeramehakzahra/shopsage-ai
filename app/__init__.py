from flask import Flask, jsonify, session
from flask_cors import CORS
from config.settings import Config
from database.db import init_db
from app.routes.admin import admin_bp
from app.routes.cart import cart_bp
from app.routes.interactions import interactions_bp
from app.routes.pages import register_page_routes
from app.routes.products import products_bp
from app.routes.recommendations import recommendations_bp
from app.routes.reviews import reviews_bp
from app.services.cart_service import get_cart_item_count


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    CORS(app)

    init_db()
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