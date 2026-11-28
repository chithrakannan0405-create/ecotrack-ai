"""Dashboard metrics and real SQL analytics routes."""

from datetime import datetime, timedelta, timezone
from flask import Blueprint, current_app, jsonify
from app.auth import login_required
from app.db import query_all, query_one
from app.routes.report_routes import _serialize_report

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")


@dashboard_bp.route("/summary", methods=["GET"])
@login_required
def summary():
    """Return real database-backed KPIs, category distribution, and 7-day reporting trends."""
    kpis = query_one(
        """
        SELECT
            COUNT(*) AS total_reports,
            SUM(CASE WHEN status IN ('pending', 'assigned', 'in_progress') THEN 1 ELSE 0 END) AS pending_reports,
            SUM(CASE WHEN status = 'collected' THEN 1 ELSE 0 END) AS completed_collections,
            SUM(CASE WHEN priority_level = 'high' AND status NOT IN ('collected', 'rejected') THEN 1 ELSE 0 END) AS high_priority_reports
        FROM waste_reports
        """
    ) or {}

    review_row = query_one(
        "SELECT COUNT(*) AS cnt FROM waste_predictions WHERE needs_manual_review = 1"
    )

    category_rows = query_all(
        """
        SELECT waste_category AS category, COUNT(*) AS count
        FROM waste_reports
        GROUP BY waste_category
        ORDER BY count DESC, category ASC
        """
    )

    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=6)
    start_str = start_date.strftime("%Y-%m-%d 00:00:00")

    trend_rows = query_all(
        """
        SELECT DATE(created_at) AS report_date,
               COUNT(*) AS submitted_count,
               SUM(CASE WHEN status = 'collected' THEN 1 ELSE 0 END) AS collected_count
        FROM waste_reports
        WHERE created_at >= %s
        GROUP BY DATE(created_at)
        ORDER BY report_date ASC
        """,
        (start_str,),
    )
    trend_map = {str(r["report_date"]): r for r in trend_rows}

    weekly_trends = []
    for offset in range(7):
        day = start_date + timedelta(days=offset)
        day_key = day.strftime("%Y-%m-%d")
        row = trend_map.get(day_key, {})
        weekly_trends.append(
            {
                "date": day_key,
                "label": day.strftime("%a %d"),
                "submitted": int(row.get("submitted_count") or 0),
                "collected": int(row.get("collected_count") or 0),
            }
        )

    recent_priority = query_all(
        """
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
        WHERE r.status NOT IN ('collected', 'rejected')
        ORDER BY r.priority_score DESC, r.created_at ASC
        LIMIT 6
        """
    )

    classifier = current_app.extensions["classifier"]

    return jsonify(
        {
            "kpis": {
                "total_reports": int(kpis.get("total_reports") or 0),
                "pending_reports": int(kpis.get("pending_reports") or 0),
                "completed_collections": int(kpis.get("completed_collections") or 0),
                "high_priority_reports": int(kpis.get("high_priority_reports") or 0),
                "manual_review_needed": int(review_row["cnt"]) if review_row else 0,
            },
            "category_distribution": [
                {"category": r["category"], "count": int(r["count"])} for r in category_rows
            ],
            "weekly_trends": weekly_trends,
            "recent_priority_reports": [_serialize_report(r) for r in recent_priority],
            "classifier_status": classifier.status(),
        }
    ), 200
