"""EcoTrack AI Flask application factory."""

from pathlib import Path
from flask import Flask, jsonify, render_template, send_from_directory
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename

from app.config import Config
from app.db import close_db
from app.routes.admin_routes import admin_bp
from app.routes.auth_routes import auth_bp
from app.routes.collection_routes import collection_bp
from app.routes.dashboard_routes import dashboard_bp
from app.routes.report_routes import report_bp
from app.services.classifier import WasteClassifierService
from app.db import init_sqlite_db
from database.seed_helper import seed_sample_data


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the EcoTrack AI Flask application."""
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)
        if "MAX_CONTENT_LENGTH_MB" in test_config and "MAX_CONTENT_LENGTH" not in test_config:
            app.config["MAX_CONTENT_LENGTH"] = int(test_config["MAX_CONTENT_LENGTH_MB"]) * 1024 * 1024

    if app.config["DB_BACKEND"] == "sqlite":
        sqlite_path = Path(app.config["SQLITE_PATH"])
        if not sqlite_path.exists() or sqlite_path.stat().st_size == 0:
            schema_path = Path(__file__).resolve().parent.parent / "database" / "sqlite_schema.sql"
            with app.app_context():
                init_sqlite_db(schema_path)
                seed_sample_data()
                close_db()

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    app.extensions["classifier"] = WasteClassifierService(
        model_path=app.config["MODEL_PATH"],
        labels_path=app.config["CLASS_LABELS_PATH"],
        confidence_threshold=app.config["ML_CONFIDENCE_THRESHOLD"],
    )

    app.teardown_appcontext(close_db)

    app.register_blueprint(auth_bp)
    app.register_blueprint(report_bp)
    app.register_blueprint(collection_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(admin_bp)

    @app.route("/", methods=["GET"])
    def index():
        return render_template("index.html")

    @app.route("/api/health", methods=["GET"])
    def health():
        classifier_info = app.extensions["classifier"].status()
        return jsonify(
            {
                "status": "ok",
                "db_backend": app.config["DB_BACKEND"],
                "ml_model_available": classifier_info["model_available"],
            }
        ), 200

    @app.route("/api/uploads/<path:filename>", methods=["GET"])
    def serve_upload(filename: str):
        safe_name = secure_filename(filename)
        if not safe_name or safe_name != filename:
            return jsonify({"error": "Invalid upload path."}), 400
        return send_from_directory(app.config["UPLOAD_FOLDER"], safe_name)

    @app.errorhandler(413)
    def handle_file_too_large(_err):
        limit_mb = app.config.get("MAX_CONTENT_LENGTH_MB", 5)
        return jsonify({"error": f"Uploaded image exceeds the {limit_mb} MB limit."}), 413

    @app.errorhandler(HTTPException)
    def handle_http_exception(err: HTTPException):
        return jsonify({"error": err.description}), err.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(err: Exception):
        app.logger.exception("Unhandled server exception: %s", err)
        return jsonify({"error": "An unexpected server error occurred."}), 500

    return app


app = create_app()
