"""Application configuration loaded from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Base configuration for EcoTrack AI."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-in-production-ecotrack")
    TOKEN_MAX_AGE_SECONDS = int(os.getenv("TOKEN_MAX_AGE_SECONDS", str(60 * 60 * 24 * 7)))

    # Database
    DB_BACKEND = os.getenv("DB_BACKEND", "mysql").strip().lower()
    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "ecotrack_user")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "ecotrack_db")

    SQLITE_PATH = os.getenv(
        "SQLITE_PATH", str(BASE_DIR / "instance" / "ecotrack_dev.db")
    )

    # File uploads
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "app" / "uploads"))
    MAX_CONTENT_LENGTH_MB = int(os.getenv("MAX_CONTENT_LENGTH_MB", "5"))
    MAX_CONTENT_LENGTH = MAX_CONTENT_LENGTH_MB * 1024 * 1024
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # Machine Learning (TensorFlow / MobileNetV2)
    MODEL_PATH = os.getenv(
        "MODEL_PATH", str(BASE_DIR / "ml" / "models" / "ecotrack_mobilenetv2.keras")
    )
    CLASS_LABELS_PATH = os.getenv(
        "CLASS_LABELS_PATH", str(BASE_DIR / "ml" / "models" / "class_labels.json")
    )
    ML_CONFIDENCE_THRESHOLD = float(os.getenv("ML_CONFIDENCE_THRESHOLD", "0.70"))
