"""Waste reporting, AI image classification, manual review, and priority calculation routes."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import tempfile
from flask import Blueprint, current_app, jsonify, request
from app.auth import get_current_user, login_required
from app.db import execute, query_all, query_one
from app.services.classifier import WASTE_CATEGORIES
from app.services.priority import (
    calculate_priority,
    normalize_location,
    resolve_overflow_percentage,
)
from app.services.uploads import save_validated_image

report_bp = Blueprint("reports", __name__, url_prefix="/api")

VALID_STATUSES = ("pending", "assigned", "in_progress", "collected", "rejected")
VALID_CATEGORIES_WITH_PENDING = set(WASTE_CATEGORIES) | {"Pending Review"}


def _utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _count_recent_repeats(norm_loc: str, exclude_id: int = 0) -> int:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    row = query_one(
        """
        SELECT COUNT(*) AS cnt
        FROM waste_reports
        WHERE normalized_location = %s
          AND id <> %s
          AND created_at >= %s
          AND status <> 'rejected'
        """,
        (norm_loc, exclude_id, cutoff),
    )
    return int(row["cnt"]) if row else 0


def _serialize_report(row: dict) -> dict:
    item = dict(row)
    for dt_key in ("created_at", "updated_at", "collected_at", "reviewed_at"):
        if item.get(dt_key) is not None:
            item[dt_key] = str(item[dt_key])
    if item.get("image_path"):
        item["image_url"] = f"/api/uploads/{item['image_path']}"
    else:
        item["image_url"] = None
    return item


def _fetch_report_with_prediction(report_id: int) -> dict | None:
    row = query_one(
        """
        SELECT r.*,
               u.full_name AS reporter_name,
               u.email AS reporter_email,
               s.full_name AS assigned_staff_name,
               p.predicted_category,
               p.confidence_score,
               p.model_version,
               p.model_available,
               p.needs_manual_review,
               p.manual_category,
               p.reviewed_by,
               p.review_notes,
               p.reviewed_at
        FROM waste_reports r
        JOIN users u ON u.id = r.user_id
        LEFT JOIN users s ON s.id = r.assigned_to
        LEFT JOIN waste_predictions p ON p.report_id = r.id
        WHERE r.id = %s
        """,
        (report_id,),
    )
    return _serialize_report(row) if row else None


@report_bp.route("/classifier/status", methods=["GET"])
@login_required
def classifier_status():
    """Return honest status of the MobileNetV2 waste classifier."""
    classifier = current_app.extensions["classifier"]
    return jsonify(classifier.status()), 200


@report_bp.route("/classify", methods=["POST"])
@login_required
def classify_image():
    """Run MobileNetV2 waste classification on an uploaded image without creating a report."""
    if "image" not in request.files:
        return jsonify({"error": "Please upload an image file under the 'image' field."}), 400

    file_storage = request.files["image"]
    classifier = current_app.extensions["classifier"]

    with tempfile.TemporaryDirectory() as tmp_dir:
        try:
            saved_name = save_validated_image(
                file_storage,
                tmp_dir,
                current_app.config["ALLOWED_EXTENSIONS"],
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        temp_path = os.path.join(tmp_dir, saved_name)
        result = classifier.predict(temp_path)
    return jsonify(result), 200


@report_bp.route("/reports", methods=["GET"])
@login_required
def list_reports():
    """List waste reports (citizens see their own; staff/admin see all unless scope=mine)."""
    user = get_current_user()
    status_filter = (request.args.get("status") or "").strip().lower()
    priority_filter = (request.args.get("priority_level") or "").strip().lower()
    category_filter = (request.args.get("category") or "").strip()
    needs_review_filter = (request.args.get("needs_manual_review") or "").strip()
    search = (request.args.get("search") or "").strip().lower()
    scope = (request.args.get("scope") or "").strip().lower()

    clauses = ["1=1"]
    params: list = []

    if user["role"] == "citizen" or scope == "mine":
        clauses.append("r.user_id = %s")
        params.append(user["id"])

    if status_filter in VALID_STATUSES:
        clauses.append("r.status = %s")
        params.append(status_filter)

    if priority_filter in ("low", "medium", "high"):
        clauses.append("r.priority_level = %s")
        params.append(priority_filter)

    if category_filter and category_filter in VALID_CATEGORIES_WITH_PENDING:
        clauses.append("r.waste_category = %s")
        params.append(category_filter)

    if needs_review_filter in ("0", "1", "true", "false"):
        flag = 1 if needs_review_filter in ("1", "true") else 0
        clauses.append("p.needs_manual_review = %s")
        params.append(flag)

    if search:
        clauses.append("(LOWER(r.location) LIKE %s OR LOWER(COALESCE(r.description, '')) LIKE %s)")
        like = f"%{search}%"
        params.extend([like, like])

    where_sql = " AND ".join(clauses)
    rows = query_all(
        f"""
        SELECT r.*,
               u.full_name AS reporter_name,
               s.full_name AS assigned_staff_name,
               p.predicted_category,
               p.confidence_score,
               p.model_version,
               p.model_available,
               p.needs_manual_review,
               p.manual_category,
               p.review_notes
        FROM waste_reports r
        JOIN users u ON u.id = r.user_id
        LEFT JOIN users s ON s.id = r.assigned_to
        LEFT JOIN waste_predictions p ON p.report_id = r.id
        WHERE {where_sql}
        ORDER BY r.priority_score DESC, r.created_at DESC
        """,
        tuple(params),
    )
    return jsonify({"reports": [_serialize_report(r) for r in rows]}), 200


@report_bp.route("/reports/<int:report_id>", methods=["GET"])
@login_required
def get_report(report_id: int):
    """Fetch a single report with prediction details, live priority breakdown, and collection logs."""
    user = get_current_user()
    report = _fetch_report_with_prediction(report_id)
    if not report:
        return jsonify({"error": "Waste report not found."}), 404

    if user["role"] == "citizen" and report["user_id"] != user["id"]:
        return jsonify({"error": "You are not authorized to view this report."}), 403

    repeat_count = _count_recent_repeats(report["normalized_location"], exclude_id=report_id)
    ref_time = (
        datetime.fromisoformat(report["collected_at"].replace("Z", "+00:00")).replace(tzinfo=timezone.utc)
        if report["status"] in ("collected", "rejected") and report.get("collected_at")
        else datetime.now(timezone.utc)
    )
    live_priority = calculate_priority(
        overflow_percentage=report["overflow_percentage"],
        created_at=report["created_at"],
        repeat_count=repeat_count,
        reference_time=ref_time,
    )

    logs = query_all(
        """
        SELECT l.*, u.full_name AS staff_name, u.role AS staff_role
        FROM collection_logs l
        JOIN users u ON u.id = l.staff_id
        WHERE l.report_id = %s
        ORDER BY l.created_at DESC, l.id DESC
        """,
        (report_id,),
    )
    for log in logs:
        log["created_at"] = str(log["created_at"])

    return jsonify(
        {
            "report": report,
            "priority_breakdown": live_priority["breakdown"],
            "collection_logs": logs,
        }
    ), 200


@report_bp.route("/reports", methods=["POST"])
@login_required
def create_report():
    """Submit a new waste report with optional image, run ML classification, and compute priority."""
    user = get_current_user()
    is_multipart = request.content_type and "multipart/form-data" in request.content_type
    payload = request.form if is_multipart else (request.get_json(silent=True) or {})

    location = (payload.get("location") or "").strip()
    description = (payload.get("description") or "").strip()
    overflow_level_raw = payload.get("overflow_level")
    overflow_pct_raw = payload.get("overflow_percentage")
    requested_category = (payload.get("waste_category") or "").strip()
    lat_raw = payload.get("latitude")
    lng_raw = payload.get("longitude")

    if len(location) < 3 or len(location) > 255:
        return jsonify({"error": "Location must be between 3 and 255 characters."}), 400
    if len(description) > 2000:
        return jsonify({"error": "Description must be 2000 characters or fewer."}), 400

    try:
        overflow_level, overflow_pct = resolve_overflow_percentage(
            overflow_level_raw, overflow_pct_raw
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    latitude = None
    longitude = None
    if lat_raw not in (None, "") or lng_raw not in (None, ""):
        try:
            latitude = float(lat_raw)
            longitude = float(lng_raw)
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise ValueError()
        except (TypeError, ValueError):
            return jsonify({"error": "Latitude/longitude coordinates are invalid."}), 400

    if requested_category and requested_category not in WASTE_CATEGORIES:
        return jsonify(
            {"error": f"Waste category must be one of: {', '.join(WASTE_CATEGORIES)}."}
        ), 400

    image_filename = None
    prediction = {
        "model_available": False,
        "model_version": "unavailable",
        "predicted_category": None,
        "confidence_score": 0.0,
        "needs_manual_review": True,
        "message": "No image attached; manual category review required unless category specified.",
    }

    if "image" in request.files and request.files["image"].filename:
        try:
            image_filename = save_validated_image(
                request.files["image"],
                current_app.config["UPLOAD_FOLDER"],
                current_app.config["ALLOWED_EXTENSIONS"],
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        full_img_path = str(Path(current_app.config["UPLOAD_FOLDER"]) / image_filename)
        classifier = current_app.extensions["classifier"]
        prediction = classifier.predict(full_img_path)

    # Determine effective waste_category honestly:
    # 1) If user explicitly specified a valid category -> use it and note manual selection.
    # 2) Else if trained model predicted with sufficient confidence -> use predicted_category.
    # 3) Else -> 'Pending Review' and needs_manual_review = True.
    if requested_category:
        effective_category = requested_category
        manual_category = requested_category
        needs_manual_review = 0
        reviewed_by = user["id"]
        reviewed_at = _utc_now_str()
        review_notes = "Category selected by reporter at submission"
    elif prediction["model_available"] and prediction["predicted_category"] and not prediction["needs_manual_review"]:
        effective_category = prediction["predicted_category"]
        manual_category = None
        needs_manual_review = 0
        reviewed_by = None
        reviewed_at = None
        review_notes = prediction["message"]
    else:
        effective_category = "Pending Review"
        manual_category = None
        needs_manual_review = 1
        reviewed_by = None
        reviewed_at = None
        review_notes = prediction["message"]

    norm_loc = normalize_location(location)
    repeat_count = _count_recent_repeats(norm_loc, exclude_id=0)
    now_str = _utc_now_str()
    prio = calculate_priority(
        overflow_percentage=overflow_pct,
        created_at=now_str,
        repeat_count=repeat_count,
    )

    report_id = execute(
        """
        INSERT INTO waste_reports (
            user_id, location, normalized_location, latitude, longitude, description,
            image_path, overflow_level, overflow_percentage, waste_category, status,
            priority_score, priority_level, priority_explanation, created_at, updated_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s, %s, %s, %s, %s)
        """,
        (
            user["id"],
            location,
            norm_loc,
            latitude,
            longitude,
            description or None,
            image_filename,
            overflow_level,
            overflow_pct,
            effective_category,
            prio["priority_score"],
            prio["priority_level"],
            prio["priority_explanation"],
            now_str,
            now_str,
        ),
    )

    execute(
        """
        INSERT INTO waste_predictions (
            report_id, predicted_category, confidence_score, model_version,
            model_available, needs_manual_review, manual_category, reviewed_by, review_notes, reviewed_at, created_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            report_id,
            prediction["predicted_category"],
            prediction["confidence_score"],
            prediction["model_version"],
            1 if prediction["model_available"] else 0,
            needs_manual_review,
            manual_category,
            reviewed_by,
            review_notes,
            reviewed_at,
            now_str,
        ),
    )

    created_report = _fetch_report_with_prediction(report_id)
    return jsonify(
        {
            "report": created_report,
            "classification": prediction,
            "priority": prio,
        }
    ), 201


@report_bp.route("/reports/<int:report_id>/review", methods=["POST"])
@login_required
def manual_review_report(report_id: int):
    """Allow staff/admin (or the report owner) to manually verify or override waste category."""
    user = get_current_user()
    report = query_one("SELECT * FROM waste_reports WHERE id = %s", (report_id,))
    if not report:
        return jsonify({"error": "Waste report not found."}), 404

    if user["role"] == "citizen" and report["user_id"] != user["id"]:
        return jsonify({"error": "Only staff, admins, or the report submitter can review this prediction."}), 403

    data = request.get_json(silent=True) or {}
    category = (data.get("category") or "").strip()
    notes = (data.get("notes") or "").strip()

    if category not in WASTE_CATEGORIES:
        return jsonify(
            {"error": f"Category must be one of: {', '.join(WASTE_CATEGORIES)}."}
        ), 400
    if len(notes) > 500:
        return jsonify({"error": "Review notes must be 500 characters or fewer."}), 400

    now_str = _utc_now_str()
    execute(
        "UPDATE waste_reports SET waste_category = %s, updated_at = %s WHERE id = %s",
        (category, now_str, report_id),
    )
    execute(
        """
        UPDATE waste_predictions
        SET manual_category = %s,
            needs_manual_review = 0,
            reviewed_by = %s,
            review_notes = %s,
            reviewed_at = %s
        WHERE report_id = %s
        """,
        (category, user["id"], notes or f"Manually verified as {category}", now_str, report_id),
    )

    updated = _fetch_report_with_prediction(report_id)
    return jsonify({"report": updated}), 200
