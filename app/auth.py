"""Authentication, password hashing, signed token management, and RBAC decorators."""

from functools import wraps
import re
from typing import Callable, Optional
from flask import current_app, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import query_one

VALID_ROLES = ("citizen", "staff", "admin")
EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Werkzeug PBKDF2-SHA256."""
    return generate_password_hash(password, method="pbkdf2:sha256")


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against a stored password hash."""
    return check_password_hash(password_hash, password)


def validate_email(email: str) -> bool:
    """Return True if email matches standard formatting."""
    return bool(email and EMAIL_REGEX.match(email.strip()))


def _get_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="ecotrack-auth-v1")


def create_auth_token(user: dict) -> str:
    """Generate a signed timed token encoding the user's id and role."""
    serializer = _get_serializer()
    return serializer.dumps({"user_id": user["id"], "role": user["role"]})


def verify_auth_token(token: str) -> Optional[dict]:
    """Decode and validate an auth token, returning payload dict or None."""
    serializer = _get_serializer()
    max_age = current_app.config["TOKEN_MAX_AGE_SECONDS"]
    try:
        return serializer.loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None


def _extract_bearer_token() -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        return token or None
    return None


def get_current_user() -> Optional[dict]:
    """Load the authenticated active user from the Bearer token, or return None."""
    if hasattr(g, "current_user"):
        return g.current_user

    token = _extract_bearer_token()
    if not token:
        g.current_user = None
        return None

    payload = verify_auth_token(token)
    if not payload or "user_id" not in payload:
        g.current_user = None
        return None

    user = query_one(
        "SELECT id, full_name, email, role, is_active, created_at FROM users WHERE id = %s",
        (payload["user_id"],),
    )
    if not user or not user["is_active"]:
        g.current_user = None
        return None

    g.current_user = user
    return user


def login_required(fn: Callable) -> Callable:
    """Require a valid active authenticated user."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required."}), 401
        return fn(*args, **kwargs)

    return wrapper


def roles_required(*allowed_roles: str) -> Callable:
    """Require an authenticated user whose role is in allowed_roles."""
    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user:
                return jsonify({"error": "Authentication required."}), 401
            if user["role"] not in allowed_roles:
                return jsonify({"error": "Insufficient permissions for this action."}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator
