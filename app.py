"""Main Flask application entry point and configuration."""

from datetime import datetime
import os
import secrets

from flask import Flask, abort, jsonify, render_template, request, session
from mysql.connector import Error as MySQLError

from config import Config
from routes import admin_bp, auth_bp, event_bp, is_ajax_request


def create_app(config_class=Config):
    """Application factory creating and configuring the Flask app."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    def get_csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        return session["csrf_token"]

    @app.before_request
    def csrf_protect():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            expected = session.get("csrf_token")
            provided = (
                request.form.get("csrf_token")
                or request.headers.get("X-CSRF-Token")
                or (request.get_json(silent=True) or {}).get("csrf_token")
            )
            if not expected or not provided or not secrets.compare_digest(str(expected), str(provided)):
                if is_ajax_request():
                    return jsonify({"ok": False, "error": "Invalid or missing CSRF token. Please reload the page."}), 400
                abort(400, description="Invalid or missing CSRF token.")

    @app.context_processor
    def inject_template_globals():
        return {
            "csrf_token": get_csrf_token,
            "current_year": datetime.now().year,
            "current_user": {
                "is_authenticated": bool(session.get("user_id")),
                "id": session.get("user_id"),
                "name": session.get("user_name"),
                "email": session.get("user_email"),
                "role": session.get("user_role"),
                "student_id": session.get("student_id"),
                "department": session.get("department"),
            },
        }

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    app.register_blueprint(auth_bp)
    app.register_blueprint(event_bp)
    app.register_blueprint(admin_bp)

    @app.errorhandler(404)
    def handle_404(error):
        if is_ajax_request():
            return jsonify({"ok": False, "error": "Resource not found."}), 404
        return render_template("index.html", events=[], filters={}, categories=Config.EVENT_CATEGORIES, page_error="Page not found (404)."), 404

    @app.errorhandler(MySQLError)
    def handle_db_error(error):
        if is_ajax_request():
            return jsonify({"ok": False, "error": "Database connection error. Please check MySQL configuration."}), 500
        return (
            "<h2>Database Connection Error</h2>"
            "<p>Unable to connect to MySQL. Please ensure the MySQL service is running and "
            "<code>.env</code> credentials match your <code>schema.sql</code> setup.</p>",
            500,
        )

    @app.errorhandler(500)
    def handle_500(error):
        if is_ajax_request():
            return jsonify({"ok": False, "error": "An unexpected server error occurred."}), 500
        return "<h2>Server Error (500)</h2><p>Something went wrong. Please try again.</p>", 500

    return app


app = create_app()

if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "1") == "1"
    app.run(host="0.0.0.0", port=5000, debug=debug_mode)
