"""Administrator routes: user management, report management, and location/staff analytics."""

from datetime import datetime, timezone
from flask import Blueprint, jsonify, request
from app.auth import VALID_ROLES, get_current_user, roles_required
from app.db import execute, query_all, query_one
from app.routes.report_routes import VALID_STATUSES, _serialize_report

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def _utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@admin_bp.route("/users", methods=["GET"])
@roles_required("admin")
def list_users():
    """List all registered users with report/collection activity counts."""
    rows = query_all(
        """
        SELECT u.id, u.full_name, u.email, u.role, u.is_active, u.created_at,
               (SELECT COUNT(*) FROM waste_reports wr WHERE wr.user_id = u.id) AS reports_submitted,
               (SELECT COUNT(*) FROM waste_reports wr WHERE wr.assigned_to = u.id AND wr.status = 'collected') AS collections_completed
        FROM users u
        ORDER BY u.created_at DESC, u.id ASC
        """
    )
    for r in rows:
        r["created_at"] = str(r["created_at"])
        r["is_active"] = bool(r["is_active"])
    return jsonify({"users": rows}), 200


@admin_bp.route("/users/<int:user_id>", methods=["PATCH"])
@roles_required("admin")
def update_user(user_id: int):
    """Update a user's role or active status (prevents admin self-lockout)."""
    current = get_current_user()
    target = query_one(
        "SELECT id, full_name, email, role, is_active FROM users WHERE id = %s",
        (user_id,),
    )
    if not target:
        return jsonify({"error": "User not found."}), 404

    data = request.get_json(silent=True) or {}
    new_role = (data.get("role") or target["role"]).strip().lower()
    is_active = target["is_active"] if "is_active" not in data else (1 if data["is_active"] else 0)

    if new_role not in VALID_ROLES:
        return jsonify({"error": f"Role must be one of: {', '.join(VALID_ROLES)}."}), 400

    if target["id"] == current["id"] and (new_role != "admin" or is_active == 0):
        return jsonify({"error": "Administrators cannot demote or deactivate their own account."}), 400

    execute(
        "UPDATE users SET role = %s, is_active = %s, updated_at = %s WHERE id = %s",
        (new_role, is_active, _utc_now_str(), user_id),
    )
    updated = query_one(
        "SELECT id, full_name, email, role, is_active, created_at FROM users WHERE id = %s",
        (user_id,),
    )
    updated["created_at"] = str(updated["created_at"])
    updated["is_active"] = bool(updated["is_active"])
    return jsonify({"user": updated}), 200


@admin_bp.route("/reports", methods=["GET"])
@roles_required("admin")
def admin_list_reports():
    """List all reports for administrative oversight."""
    status_filter = (request.args.get("status") or "").strip().lower()
    clauses = ["1=1"]
    params: list = []
    if status_filter in VALID_STATUSES:
        clauses.append("r.status = %s")
        params.append(status_filter)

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
        WHERE {' AND '.join(clauses)}
        ORDER BY r.priority_score DESC, r.created_at DESC
        """,
        tuple(params),
    )
    return jsonify({"reports": [_serialize_report(r) for r in rows]}), 200


@admin_bp.route("/reports/<int:report_id>", methods=["DELETE"])
@roles_required("admin")
def admin_delete_report(report_id: int):
    """Delete an invalid or duplicate waste report (cascades predictions & logs)."""
    existing = query_one("SELECT id FROM waste_reports WHERE id = %s", (report_id,))
    if not existing:
        return jsonify({"error": "Waste report not found."}), 404
    execute("DELETE FROM waste_reports WHERE id = %s", (report_id,))
    return jsonify({"deleted": True, "id": report_id}), 200


@admin_bp.route("/analytics", methods=["GET"])
@roles_required("admin")
def admin_analytics():
    """Return location-wise reports, waste analytics, and staff collection performance."""
    location_reports = query_all(
        """
        SELECT MAX(location) AS location,
               normalized_location,
               COUNT(*) AS total_reports,
               SUM(CASE WHEN status = 'collected' THEN 1 ELSE 0 END) AS collected_count,
               SUM(CASE WHEN status IN ('pending', 'assigned', 'in_progress') THEN 1 ELSE 0 END) AS open_count,
               SUM(CASE WHEN priority_level = 'high' AND status NOT IN ('collected', 'rejected') THEN 1 ELSE 0 END) AS high_priority_count,
               ROUND(AVG(overflow_percentage), 1) AS avg_overflow
        FROM waste_reports
        GROUP BY normalized_location
        ORDER BY total_reports DESC, high_priority_count DESC
        """
    )

    collection_performance = query_all(
        """
        SELECT u.id AS staff_id,
               u.full_name,
               u.role,
               COUNT(DISTINCT r.id) AS assigned_total,
               SUM(CASE WHEN r.status = 'collected' THEN 1 ELSE 0 END) AS collected_total,
               SUM(CASE WHEN r.status IN ('assigned', 'in_progress') THEN 1 ELSE 0 END) AS active_total,
               (SELECT COUNT(*) FROM collection_logs cl WHERE cl.staff_id = u.id) AS log_actions
        FROM users u
        LEFT JOIN waste_reports r ON r.assigned_to = u.id
        WHERE u.role IN ('staff', 'admin') AND u.is_active = 1
        GROUP BY u.id, u.full_name, u.role
        ORDER BY collected_total DESC, assigned_total DESC
        """
    )
    for row in collection_performance:
        assigned = int(row["assigned_total"] or 0)
        collected = int(row["collected_total"] or 0)
        row["assigned_total"] = assigned
        row["collected_total"] = collected
        row["active_total"] = int(row["active_total"] or 0)
        row["log_actions"] = int(row["log_actions"] or 0)
        row["completion_rate"] = round((collected / assigned) * 100.0, 1) if assigned > 0 else 0.0

    priority_breakdown = query_all(
        """
        SELECT priority_level, COUNT(*) AS count
        FROM waste_reports
        GROUP BY priority_level
        ORDER BY count DESC
        """
    )

    status_breakdown = query_all(
        """
        SELECT status, COUNT(*) AS count
        FROM waste_reports
        GROUP BY status
        ORDER BY count DESC
        """
    )

    category_analytics = query_all(
        """
        SELECT waste_category AS category,
               COUNT(*) AS count,
               ROUND(AVG(overflow_percentage), 1) AS avg_overflow,
               ROUND(AVG(priority_score), 1) AS avg_priority
        FROM waste_reports
        GROUP BY waste_category
        ORDER BY count DESC
        """
    )

    return jsonify(
        {
            "location_reports": location_reports,
            "collection_performance": collection_performance,
            "priority_breakdown": priority_breakdown,
            "status_breakdown": status_breakdown,
            "category_analytics": category_analytics,
        }
    ), 200
