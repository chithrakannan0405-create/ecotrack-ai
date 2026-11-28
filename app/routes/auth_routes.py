"""Authentication routes: register, login, current user profile."""

from flask import Blueprint, jsonify, request
from app.auth import (
    create_auth_token,
    get_current_user,
    hash_password,
    login_required,
    validate_email,
    verify_password,
)
from app.db import execute, query_one

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.route("/register", methods=["POST"])
def register():
    """Register a new citizen account with validated input and hashed password."""
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if len(full_name) < 2 or len(full_name) > 120:
        return jsonify({"error": "Full name must be between 2 and 120 characters."}), 400
    if not validate_email(email):
        return jsonify({"error": "Please provide a valid email address."}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters long."}), 400

    existing = query_one("SELECT id FROM users WHERE email = %s", (email,))
    if existing:
        return jsonify({"error": "An account with this email already exists."}), 409

    pw_hash = hash_password(password)
    user_id = execute(
        "INSERT INTO users (full_name, email, password_hash, role, is_active) VALUES (%s, %s, %s, 'citizen', 1)",
        (full_name, email, pw_hash),
    )
    user = query_one(
        "SELECT id, full_name, email, role, is_active, created_at FROM users WHERE id = %s",
        (user_id,),
    )
    token = create_auth_token(user)
    return jsonify({"token": token, "user": user}), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    """Authenticate an existing active user and return a signed bearer token."""
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    user_row = query_one(
        "SELECT id, full_name, email, password_hash, role, is_active, created_at FROM users WHERE email = %s",
        (email,),
    )
    if not user_row or not verify_password(user_row["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401
    if not user_row["is_active"]:
        return jsonify({"error": "This account has been deactivated. Contact an administrator."}), 403

    user = {
        "id": user_row["id"],
        "full_name": user_row["full_name"],
        "email": user_row["email"],
        "role": user_row["role"],
        "is_active": user_row["is_active"],
        "created_at": str(user_row["created_at"]),
    }
    token = create_auth_token(user)
    return jsonify({"token": token, "user": user}), 200


@auth_bp.route("/me", methods=["GET"])
@login_required
def me():
    """Return the authenticated user's profile."""
    user = get_current_user()
    return jsonify({"user": user}), 200


@auth_bp.route("/me", methods=["PATCH"])
@login_required
def update_profile():
    """Update the authenticated user's display name and optional password."""
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    password = data.get("password") or ""

    if len(full_name) < 2 or len(full_name) > 120:
        return jsonify({"error": "Full name must be between 2 and 120 characters."}), 400
    if password and len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters long."}), 400

    if password:
        execute(
            "UPDATE users SET full_name = %s, password_hash = %s WHERE id = %s",
            (full_name, hash_password(password), user["id"]),
        )
    else:
        execute(
            "UPDATE users SET full_name = %s WHERE id = %s",
            (full_name, user["id"]),
        )

    updated = query_one(
        "SELECT id, full_name, email, role, is_active, created_at FROM users WHERE id = %s",
        (user["id"],),
    )
    return jsonify({"user": updated}), 200
