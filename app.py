"""MessMate – Smart Hostel Dining Experience (Application Factory & Entry Point)."""

from __future__ import annotations

import logging
import os

from flask import Flask, jsonify, render_template, request

from config import Config
from database import init_db
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.public import public_bp
from routes.student import student_bp
from services.security import get_csrf_token
from workers.analytics_worker import AnalyticsWorkerManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


def create_app(start_worker: bool = False, db_path: str | None = None, seed: bool = True) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if db_path:
        app.config["DATABASE_PATH"] = db_path

    # Ensure database schema and demo data exist
    init_db(db_path=app.config["DATABASE_PATH"], seed=seed)

    # Register blueprints
    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(admin_bp)

    # Configure multiprocessing analytics worker manager
    worker_manager = AnalyticsWorkerManager(db_path=app.config["DATABASE_PATH"])
    app.extensions["worker_manager"] = worker_manager
    if start_worker and app.config.get("ENABLE_ANALYTICS_WORKER", True):
        worker_manager.start()

    # Global template context (CSRF token, app metadata)
    @app.context_processor
    def inject_globals():
        return {
            "app_name": app.config["APP_NAME"],
            "app_tagline": app.config["APP_TAGLINE"],
            "csrf_token": get_csrf_token,
        }

    # Security response headers
    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    # Custom error pages
    @app.errorhandler(404)
    def handle_404(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Requested API endpoint was not found."}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def handle_500(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "An unexpected server error occurred."}), 500
        return render_template("errors/500.html"), 500

    return app


# Module-level app for WSGI servers (gunicorn/waitress) without auto-spawning duplicates
app = create_app(start_worker=False)


if __name__ == "__main__":
    # Safe multiprocessing startup on Windows (spawn) & Werkzeug reloader guard
    debug_mode = os.environ.get("MESSMATE_DEBUG", "0") == "1"
    host = os.environ.get("MESSMATE_HOST", "127.0.0.1")
    port = int(os.environ.get("MESSMATE_PORT", "5000"))

    if not debug_mode or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        app.extensions["worker_manager"].start(force=not debug_mode)

    try:
        app.run(host=host, port=port, debug=debug_mode, threaded=True)
    finally:
        app.extensions["worker_manager"].stop()
