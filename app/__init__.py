from flask import Flask, jsonify
from flask_cors import CORS
from config.settings import Config
from database.db import init_db
from app.routes.products import products_bp


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    CORS(app)

    init_db()
    app.register_blueprint(products_bp)

    @app.get("/")
    def home():
        return jsonify({
            "service": "ShopSage AI",
            "status": "running"
        }), 200

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({"error": "Internal server error"}), 500

    return app