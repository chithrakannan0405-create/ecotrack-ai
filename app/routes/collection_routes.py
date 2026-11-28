"""Collection management routes for staff and administrators."""

from datetime import datetime, timezone
from flask import Blueprint, current_app, jsonify, request
from app.auth import get_current_user, login_required, roles_required
from app.db import execute, query_all, query_one
from app.routes.report_routes import VALID_STATUSES, _fetch_report_with_prediction, _serialize_report

collection_bp = Blueprint("collections", __name__, url_prefix="/api/collections")


def _utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _ensure_schedule_table():
    """Create the schedule table for existing SQLite databases upgraded at runtime."""
    backend = current_app.config["DB_BACKEND"]
    if backend == "sqlite":
        execute(
            """
            CREATE TABLE IF NOT EXISTS collection_schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_id INTEGER NOT NULL,
                staff_id INTEGER NOT NULL,
                scheduled_at DATETIME NOT NULL,
                route_order INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'scheduled',
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (report_id) REFERENCES waste_reports(id) ON DELETE CASCADE,
                FOREIGN KEY (staff_id) REFERENCES users(id) ON DELETE RESTRICT
            )
            """
        )


@collection_bp.route("", methods=["GET"])
@roles_required("staff", "admin")
def list_collection_queue():
    """Return prioritized collection queue for staff/admin."""
    _ensure_schedule_table()
    status_filter = (request.args.get("status") or "").strip().lower()
    priority_filter = (request.args.get("priority_level") or "").strip().lower()
    assigned_only = (request.args.get("assigned_to_me") or "").strip().lower() in ("1", "true")
    user = get_current_user()

    clauses = ["1=1"]
    params: list = []

    if status_filter in VALID_STATUSES:
        clauses.append("r.status = %s")
        params.append(status_filter)
    elif status_filter == "active":
        clauses.append("r.status IN ('pending', 'assigned', 'in_progress')")

    if priority_filter in ("low", "medium", "high"):
        clauses.append("r.priority_level = %s")
        params.append(priority_filter)

    if assigned_only:
        clauses.append("r.assigned_to = %s")
        params.append(user["id"])

    where_sql = " AND ".join(clauses)
    rows = query_all(
        f"""
        SELECT r.*,
               u.full_name AS reporter_name,
               s.full_name AS assigned_staff_name,
               p.predicted_category,
               p.confidence_score,
               p.needs_manual_review,
               p.manual_category
        FROM waste_reports r
        JOIN users u ON u.id = r.user_id
        LEFT JOIN users s ON s.id = r.assigned_to
        LEFT JOIN waste_predictions p ON p.report_id = r.id
        WHERE {where_sql}
        ORDER BY
            CASE WHEN r.status IN ('collected', 'rejected') THEN 1 ELSE 0 END ASC,
            r.priority_score DESC,
            r.created_at ASC
        """,
        tuple(params),
    )

    staff_members = query_all(
        "SELECT id, full_name, email, role FROM users WHERE role IN ('staff', 'admin') AND is_active = 1 ORDER BY full_name ASC"
    )
    return jsonify(
        {
            "reports": [_serialize_report(r) for r in rows],
            "staff_members": staff_members,
        }
    ), 200


@collection_bp.route("/schedule", methods=["GET"])
@roles_required("staff", "admin")
def list_collection_schedule():
    """List scheduled route stops for staff or all staff when an admin is logged in."""
    _ensure_schedule_table()
    user = get_current_user()
    date_filter = (request.args.get("date") or "").strip()

    clauses = ["cs.status = 'scheduled'"]
    params: list = []
    if user["role"] == "staff":
        clauses.append("cs.staff_id = %s")
        params.append(user["id"])
    if date_filter:
        clauses.append("substr(cs.scheduled_at, 1, 10) = %s")
        params.append(date_filter)

    rows = query_all(
        f"""
        SELECT cs.*, r.location, r.priority_level, r.priority_score,
               r.status AS report_status, r.latitude, r.longitude,
               u.full_name AS staff_name
        FROM collection_schedules cs
        JOIN waste_reports r ON r.id = cs.report_id
        JOIN users u ON u.id = cs.staff_id
        WHERE {' AND '.join(clauses)}
        ORDER BY cs.scheduled_at ASC, cs.route_order ASC
        """,
        tuple(params),
    )
    return jsonify({"schedule": rows}), 200


@collection_bp.route("/<int:report_id>/schedule", methods=["PUT"])
@roles_required("staff", "admin")
def schedule_collection(report_id: int):
    """Create or replace a scheduled route stop for a waste report."""
    _ensure_schedule_table()
    report = query_one("SELECT id, status FROM waste_reports WHERE id = %s", (report_id,))
    if not report:
        return jsonify({"error": "Waste report not found."}), 404

    data = request.get_json(silent=True) or {}
    scheduled_at = (data.get("scheduled_at") or "").strip()
    notes = (data.get("notes") or "").strip()
    assigned_to_raw = data.get("assigned_to")
    route_order_raw = data.get("route_order", 0)

    try:
        scheduled_dt = datetime.fromisoformat(scheduled_at.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return jsonify({"error": "scheduled_at must be a valid ISO date and time."}), 400

    if scheduled_dt < datetime.now(scheduled_dt.tzinfo):
        return jsonify({"error": "Scheduled time must be in the future."}), 400
    if len(notes) > 500:
        return jsonify({"error": "Schedule notes must be 500 characters or fewer."}), 400

    try:
        route_order = max(0, int(route_order_raw))
    except (TypeError, ValueError):
        route_order = 0

    user = get_current_user()
    staff_id = user["id"]
    if assigned_to_raw not in (None, ""):
        try:
            candidate_id = int(assigned_to_raw)
        except (TypeError, ValueError):
            return jsonify({"error": "assigned_to must be a valid staff user id."}), 400
        staff = query_one(
            "SELECT id, role, is_active FROM users WHERE id = %s",
            (candidate_id,),
        )
        if not staff or not staff["is_active"] or staff["role"] not in ("staff", "admin"):
            return jsonify({"error": "Assignee must be an active staff or admin user."}), 400
        staff_id = candidate_id

    existing = query_one(
        "SELECT id FROM collection_schedules WHERE report_id = %s",
        (report_id,),
    )
    scheduled_value = scheduled_dt.strftime("%Y-%m-%d %H:%M:%S")
    now_value = _utc_now_str()
    if existing:
        execute(
            """
            UPDATE collection_schedules
            SET staff_id = %s, scheduled_at = %s, route_order = %s, notes = %s,
                status = 'scheduled', updated_at = %s
            WHERE report_id = %s
            """,
            (staff_id, scheduled_value, route_order, notes, now_value, report_id),
        )
    else:
        execute(
            """
            INSERT INTO collection_schedules
                (report_id, staff_id, scheduled_at, route_order, notes, status, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, 'scheduled', %s, %s)
            """,
            (report_id, staff_id, scheduled_value, route_order, notes, now_value, now_value),
        )

    execute(
        "UPDATE waste_reports SET assigned_to = %s, status = 'assigned', updated_at = %s WHERE id = %s",
        (staff_id, now_value, report_id),
    )
    schedule = query_one(
        """
        SELECT cs.*, u.full_name AS staff_name
        FROM collection_schedules cs
        JOIN users u ON u.id = cs.staff_id
        WHERE cs.report_id = %s
        """,
        (report_id,),
    )
    return jsonify({"schedule": schedule, "message": "Collection route stop scheduled."}), 200


@collection_bp.route("/<int:report_id>/status", methods=["PATCH"])
@roles_required("staff", "admin")
def update_collection_status(report_id: int):
    """Update collection status, optional assignee, and record an audit log in collection_logs."""
    user = get_current_user()
    report = query_one("SELECT * FROM waste_reports WHERE id = %s", (report_id,))
    if not report:
        return jsonify({"error": "Waste report not found."}), 404

    data = request.get_json(silent=True) or {}
    new_status = (data.get("new_status") or data.get("status") or "").strip().lower()
    notes = (data.get("notes") or "").strip()
    assigned_to_raw = data.get("assigned_to")

    if new_status not in VALID_STATUSES:
        return jsonify(
            {"error": f"Status must be one of: {', '.join(VALID_STATUSES)}."}
        ), 400
    if len(notes) > 500:
        return jsonify({"error": "Collection notes must be 500 characters or fewer."}), 400

    assigned_to = report["assigned_to"]
    if assigned_to_raw is not None and str(assigned_to_raw).strip() != "":
        try:
            candidate_id = int(assigned_to_raw)
        except (TypeError, ValueError):
            return jsonify({"error": "assigned_to must be a valid user id."}), 400
        assignee = query_one(
            "SELECT id, role, is_active FROM users WHERE id = %s", (candidate_id,)
        )
        if not assignee or not assignee["is_active"] or assignee["role"] not in ("staff", "admin"):
            return jsonify({"error": "Assignee must be an active staff or admin user."}), 400
        assigned_to = candidate_id
    elif new_status in ("assigned", "in_progress", "collected") and assigned_to is None:
        assigned_to = user["id"]

    now_str = _utc_now_str()
    collected_at = now_str if new_status == "collected" else (None if new_status != "collected" and report["status"] == "collected" else report["collected_at"])

    execute(
        """
        UPDATE waste_reports
        SET status = %s,
            assigned_to = %s,
            collected_at = %s,
            updated_at = %s
        WHERE id = %s
        """,
        (new_status, assigned_to, collected_at, now_str, report_id),
    )

    execute(
        """
        INSERT INTO collection_logs (report_id, staff_id, previous_status, new_status, notes, created_at)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            report_id,
            user["id"],
            report["status"],
            new_status,
            notes or f"Status updated from {report['status']} to {new_status}",
            now_str,
        ),
    )

    updated = _fetch_report_with_prediction(report_id)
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

    return jsonify({"report": updated, "collection_logs": logs}), 200


@collection_bp.route("/<int:report_id>/logs", methods=["GET"])
@login_required
def get_collection_logs(report_id: int):
    """Fetch collection history logs for a report (owner, staff, or admin)."""
    user = get_current_user()
    report = query_one("SELECT id, user_id FROM waste_reports WHERE id = %s", (report_id,))
    if not report:
        return jsonify({"error": "Waste report not found."}), 404

    if user["role"] == "citizen" and report["user_id"] != user["id"]:
        return jsonify({"error": "You are not authorized to view logs for this report."}), 403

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

    return jsonify({"logs": logs}), 200
